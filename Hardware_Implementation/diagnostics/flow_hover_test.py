"""Standalone Flow Deck hover test. No ROS, no hub, no bridge.

Takes off to a low height, holds position with vx = vy = 0 using only the
Flow Deck (Kalman estimator), then lands. Proves whether the drone itself can
hover stably before anything is connected to ROS.

SAFETY: propeller guards, clear 2 x 2 m area, textured floor (no glossy or
plain single-colour floor), good light. Ctrl+C lands immediately.

Usage (from the repository root, cfclient closed):
    python Hardware_Implementation/diagnostics/flow_hover_test.py
    python Hardware_Implementation/diagnostics/flow_hover_test.py --height 0.4 --seconds 10

Pattern / calibration flight (~45 s, needs a free area of about 1.5 x 1.5 m):
    python Hardware_Implementation/diagnostics/flow_hover_test.py --pattern
Flies left, right, forward, back (0.3 m each, returning to the centre), then up
and down 0.2 m, holding an absolute height target. Saves
commanded vs measured displacement, hover thrust and battery to
logs/flow_calibration_flight_*.json.

Circle flight (position control, returns to the centre):
    python Hardware_Implementation/diagnostics/flow_hover_test.py --circle --radius 0.3 --laps 2
    (vertical by default; --plane horizontal for a circle parallel to the floor)
"""

import argparse
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import sys
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.syncLogger import SyncLogger

MAX_DRIFT_M = 0.6          # land if it wanders further than this from takeoff
MAX_TILT_DEG = 30.0        # cut motors above this (crash / flip)
PERIOD = 0.05              # 20 Hz setpoints


def param_on(cf, name):
    if cf.param.toc.get_element_by_complete_name(name) is None:
        return False
    try:
        return int(float(cf.param.get_value(name))) != 0
    except (TypeError, ValueError):
        return False


def preflight(scf):
    cf = scf.cf
    problems = []
    if not (param_on(cf, 'deck.bcFlow2') or param_on(cf, 'deck.bcFlow')):
        problems.append('Flow Deck no detectado (revisa los pines; reinicia el dron).')
    if cf.param.toc.get_element_by_complete_name('system.selftestPassed') is not None \
            and not param_on(cf, 'system.selftestPassed'):
        problems.append('Autotest del firmware fallido (deck mal conectado).')
    if param_on(cf, 'deck.bcLoco'):
        if cf.param.toc.get_element_by_complete_name('loco.fwdToEstimator') is not None:
            cf.param.set_value('loco.fwdToEstimator', '0')
            print('Aviso: Loco deck montado; aislado del estimador. Mejor quitarlo para esta prueba.')
        else:
            problems.append('Loco deck montado y sin forma de aislarlo: quitalo fisicamente.')

    cfg = LogConfig(name='Preflight', period_in_ms=100)
    cfg.add_variable('pm.vbat', 'float')
    with SyncLogger(scf, cfg) as logger:
        volts = [next(logger)[1]['pm.vbat'] for _ in range(5)]
    vbat = sum(volts) / len(volts)
    print(f'Bateria: {vbat:.2f} V (solo informativo, no bloquea el despegue)')
    return problems


def reset_estimator(scf):
    cf = scf.cf
    cf.param.set_value('stabilizer.estimator', '2')
    cf.param.set_value('kalman.resetEstimation', '1')
    time.sleep(0.1)
    cf.param.set_value('kalman.resetEstimation', '0')

    cfg = LogConfig(name='Kalman', period_in_ms=100)
    for name in ('kalman.varPX', 'kalman.varPY', 'kalman.varPZ'):
        cfg.add_variable(name, 'float')
    history = {k: [1000.0] * 10 for k in ('kalman.varPX', 'kalman.varPY', 'kalman.varPZ')}
    started = time.monotonic()
    with SyncLogger(scf, cfg) as logger:
        for _, data, _ in logger:
            for key, values in history.items():
                values.append(data[key])
                values.pop(0)
            if all(max(v) - min(v) < 0.001 for v in history.values()):
                print('Estimador convergido.')
                return True
            if time.monotonic() - started > 5:
                return False


MOVES = (  # (name, direction x, y, z) in the Crazyflie world frame: +x forward, +y left, +z up
    ('izquierda', 0, 1, 0), ('centro', 0, -1, 0),
    ('derecha', 0, -1, 0), ('centro', 0, 1, 0),
    ('adelante', 1, 0, 0), ('centro', -1, 0, 0),
    ('atras', -1, 0, 0), ('centro', 1, 0, 0),
    ('arriba', 0, 0, 1), ('abajo', 0, 0, -1),
)


def build_segments(args):
    """List of (name, move_name, velocity, duration). Hover-only without --pattern."""
    if not args.pattern:
        return [('hover', None, (0.0, 0.0, 0.0), args.seconds)]
    segments = [('hover', None, (0.0, 0.0, 0.0), 2.0)]
    for name, dx, dy, dz in MOVES:
        distance = args.z_step if dz else args.distance
        duration = distance / args.speed
        segments.append(('mover', name, (dx * args.speed, dy * args.speed, dz * args.speed), duration))
        segments.append(('pausa', name, (0.0, 0.0, 0.0), args.hold))
    segments.append(('hover', None, (0.0, 0.0, 0.0), 2.0))
    return segments


def segment_at(segments, t):
    """Current segment index and expected (x, y, dz) displacement at time t after the climb."""
    expected = [0.0, 0.0, 0.0]
    elapsed = 0.0
    for index, (_, _, velocity, duration) in enumerate(segments):
        if t < elapsed + duration:
            dt = t - elapsed
            return index, [e + v * dt for e, v in zip(expected, velocity)]
        expected = [e + v * duration for e, v in zip(expected, velocity)]
        elapsed += duration
    return None, expected


def write_calibration(path, args, records, thrust, squal, vbat, max_tilt, max_error, reason):
    """Per move: commanded vs measured displacement, plus hover thrust and battery."""
    moves = []
    for name, commanded, start, end in records:
        distance = args.z_step if commanded[2] else args.distance
        delta = [e - s for e, s in zip(end, start)]
        axis = 0 if commanded[0] else 1 if commanded[1] else 2
        sign = commanded[axis]
        along = delta[axis] * sign
        cross = math.sqrt(sum(d * d for i, d in enumerate(delta) if i != axis))
        moves.append({'movimiento': name, 'eje': 'xyz'[axis], 'ordenado_m': round(distance, 3),
                      'medido_m': round(along, 3), 'ratio': round(along / distance, 2),
                      'error_cruzado_m': round(cross, 3)})
    ratios = {axis: [m['ratio'] for m in moves if m['eje'] == axis] for axis in 'xyz'}
    summary = {
        'fecha': datetime.now().isoformat(timespec='seconds'),
        'resultado': reason,
        'altura_m': args.height, 'velocidad_m_s': args.speed,
        'bateria_v': {'inicio': round(vbat[0], 2), 'fin': round(vbat[-1], 2)} if vbat else None,
        'empuje_hover_medio': round(sum(thrust) / len(thrust)) if thrust else None,
        'squal_medio': round(sum(squal) / len(squal)) if squal else None,
        'inclinacion_max_deg': round(max_tilt, 1),
        'error_seguimiento_max_m': round(max_error, 3),
        'ratio_medio_por_eje': {a: round(sum(r) / len(r), 2) for a, r in ratios.items() if r},
        'movimientos': moves,
    }
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    return summary


CIRCLE_RAMP_S = 2.5   # centre -> edge and edge -> centre
CIRCLE_SETTLE_S = 2.0


def circle_duration(args):
    return 2 * CIRCLE_RAMP_S + args.laps * 2 * math.pi * args.radius / args.speed + CIRCLE_SETTLE_S


def circle_target(args, t):
    """Phase and (x, y, dz) target t seconds after the climb: centre -> edge, laps, edge -> centre.

    Vertical (default): circle in the y-z plane (left/right + up/down), so a person
    standing in front of or behind the drone sees it. Horizontal: x-y plane.
    """
    r = args.radius

    def point(a, b):  # a: first circle axis, b: second
        return (0.0, a, b) if args.plane == 'vertical' else (a, b, 0.0)

    if t < CIRCLE_RAMP_S:
        u = t / CIRCLE_RAMP_S
        return ('al_borde', *point(r * (3 * u * u - 2 * u ** 3), 0.0))
    t -= CIRCLE_RAMP_S
    lap_s = 2 * math.pi * r / args.speed
    if t < args.laps * lap_s:
        theta = 2 * math.pi * t / lap_s
        return ('circulo', *point(r * math.cos(theta), r * math.sin(theta)))
    t -= args.laps * lap_s
    if t < CIRCLE_RAMP_S:
        u = t / CIRCLE_RAMP_S
        return ('regreso', *point(r * (1 - (3 * u * u - 2 * u ** 3)), 0.0))
    return 'hover', 0.0, 0.0, 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--uri', default='radio://0/80/2M/E7E7E7E7E7')
    parser.add_argument('--height', type=float, default=0.4)
    parser.add_argument('--seconds', type=float, default=10.0, help='Duracion del hover sin --pattern')
    parser.add_argument('--pattern', action='store_true',
                        help='Recorrido izquierda/derecha/adelante/atras/arriba/abajo y resumen de calibracion')
    parser.add_argument('--distance', type=float, default=0.3, help='Distancia horizontal de cada movimiento (m)')
    parser.add_argument('--z-step', type=float, default=0.2, help='Subida/bajada en el recorrido (m)')
    parser.add_argument('--speed', type=float, default=0.2, help='Velocidad de los movimientos (m/s)')
    parser.add_argument('--hold', type=float, default=2.0, help='Pausa quieto tras cada movimiento (s)')
    parser.add_argument('--circle', action='store_true',
                        help='Circulo con control de posicion: va al borde, da vueltas y vuelve al centro')
    parser.add_argument('--radius', type=float, default=0.3, help='Radio del circulo (m)')
    parser.add_argument('--laps', type=int, default=2, help='Vueltas del circulo')
    parser.add_argument('--plane', choices=('vertical', 'horizontal'), default='vertical',
                        help='vertical: izquierda/derecha + arriba/abajo (por defecto); horizontal: en el suelo')
    args = parser.parse_args()
    if not 0.2 <= args.height <= 1.0:
        parser.error('--height debe estar entre 0.2 y 1.0 m')
    if not 0.05 <= args.distance <= 0.5:
        parser.error('--distance debe estar entre 0.05 y 0.5 m')
    if not 0.05 <= args.z_step <= 0.3 or args.height + args.z_step > 1.0:
        parser.error('--z-step debe estar entre 0.05 y 0.3 m y la altura maxima no pasar de 1.0 m')
    if not 0.05 <= args.speed <= 0.3:
        parser.error('--speed debe estar entre 0.05 y 0.3 m/s (el puente ROS usa 0.25 como maximo)')
    if not 0.5 <= args.hold <= 5:
        parser.error('--hold debe estar entre 0.5 y 5 s')
    if args.circle and args.pattern:
        parser.error('usa --circle o --pattern, no ambos')
    if not 0.1 <= args.radius <= 0.5:
        parser.error('--radius debe estar entre 0.1 y 0.5 m')
    if not 1 <= args.laps <= 5:
        parser.error('--laps debe estar entre 1 y 5')
    if args.circle and args.plane == 'vertical':
        # The bottom of the circle must stay well above the floor (Flow Deck range, ground effect).
        lowest_centre = round(args.radius + 0.25, 2)
        if args.height < lowest_centre:
            print(f'Circulo vertical: centro subido a {lowest_centre} m para que el punto mas bajo '
                  f'quede a 0.25 m del suelo.')
            args.height = lowest_centre
        if args.height + args.radius > 1.2:
            parser.error('circulo vertical demasiado alto: reduce --radius o --height')

    stamp = f'{datetime.now():%Y%m%d_%H%M%S}'
    log_dir = Path(__file__).resolve().parents[1] / 'logs'
    mode = 'pattern' if args.pattern else 'circle' if args.circle else 'hover'
    log_path = log_dir / f'flow_{mode}_{stamp}.csv'
    calibration_path = log_dir / f'flow_calibration_flight_{stamp}.json'
    log_path.parent.mkdir(parents=True, exist_ok=True)
    segments = build_segments(args)
    max_drift_m = (args.distance + MAX_DRIFT_M if args.pattern
                   else args.radius + MAX_DRIFT_M if args.circle else MAX_DRIFT_M)
    circle_errors = []
    cflib.crtp.init_drivers()
    print(f'Conectando a {args.uri} ...')

    with SyncCrazyflie(args.uri, cf=Crazyflie(rw_cache='./cache')) as scf:
        cf = scf.cf
        problems = preflight(scf)
        if problems:
            print('NO SE DESPEGA:\n  - ' + '\n  - '.join(problems))
            return 1
        if not reset_estimator(scf):
            print('NO SE DESPEGA: el estimador no converge (suelo sin textura, poca luz o Flow Deck mal).')
            return 1

        state = {}
        cfg = LogConfig(name='Hover', period_in_ms=50)
        for name in ('stateEstimate.x', 'stateEstimate.y', 'stateEstimate.z',
                     'stabilizer.roll', 'stabilizer.pitch', 'pm.vbat'):
            cfg.add_variable(name, 'float')
        cfg.data_received_cb.add_callback(lambda _t, data, _c: state.update(data))
        cf.log.add_config(cfg)
        # Second block: one log packet holds at most 26 bytes.
        extra = LogConfig(name='HoverExtra', period_in_ms=100)
        extra.add_variable('stabilizer.thrust', 'float')
        if cf.log.toc.get_element_by_complete_name('motion.squal') is not None:
            extra.add_variable('motion.squal')
        extra.data_received_cb.add_callback(lambda _t, data, _c: state.update(data))
        cf.log.add_config(extra)
        lost = {'flag': False}
        cf.connection_lost.add_callback(lambda *_: lost.update(flag=True))

        thrust_samples, squal_samples, vbat_samples = [], [], []
        records, move_start, move_direction = [], None, None
        max_tilt = max_error = 0.0
        with log_path.open('w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(['t', 'phase', 'move', 'x', 'y', 'z', 'x_expected', 'y_expected', 'z_expected',
                             'roll', 'pitch', 'vbat', 'thrust', 'squal'])
            cfg.start()
            extra.start()
            time.sleep(0.3)
            x0, y0 = state.get('stateEstimate.x', 0.0), state.get('stateEstimate.y', 0.0)

            cf.supervisor.send_arming_request(True)
            time.sleep(0.5)
            for _ in range(10):
                cf.commander.send_setpoint(0, 0, 0, 0)
                time.sleep(PERIOD)

            start = time.monotonic()
            climb_s = 2.0
            # Hold the absolute height a bit longer: the drone lags the ramp by ~1 s.
            takeoff_s = climb_s + 1.5
            total = takeoff_s + (circle_duration(args) if args.circle
                                 else sum(segment[3] for segment in segments))
            phase, reason, max_drift = 'takeoff', 'tiempo completado', 0.0
            previous_index = None
            z_ceiling = args.height + (args.z_step if args.pattern else 0.0) + 0.3
            if args.circle and args.plane == 'vertical':
                z_ceiling += args.radius
            try:
                while (t := time.monotonic() - start) < total:
                    if lost['flag']:
                        reason = 'enlace de radio perdido (el firmware para los motores)'
                        break
                    x = state.get('stateEstimate.x', x0) - x0
                    y = state.get('stateEstimate.y', y0) - y0
                    z = state.get('stateEstimate.z', 0.0)
                    roll = state.get('stabilizer.roll', 0.0)
                    pitch = state.get('stabilizer.pitch', 0.0)
                    vbat = state.get('pm.vbat', 0.0)

                    move = ''
                    if t < takeoff_s:
                        phase = 'takeoff'
                        expected = (0.0, 0.0, args.height * min(1.0, t / climb_s))
                        cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, expected[2])
                    elif args.circle:
                        phase, tx, ty, tdz = circle_target(args, t - takeoff_s)
                        expected = (tx, ty, args.height + tdz)
                        # Absolute position target: corrects drift, unlike velocity commands.
                        cf.commander.send_position_setpoint(x0 + tx, y0 + ty, expected[2], 0.0)
                        if phase == 'circulo':
                            circle_errors.append(math.dist((x, y, z), expected))
                        if 'motion.squal' in state:
                            squal_samples.append(state['motion.squal'])
                        vbat_samples.append(vbat)
                    else:
                        index, (ex, ey, ez) = segment_at(segments, t - takeoff_s)
                        if index is None:
                            break
                        phase, move, velocity, _ = segments[index]
                        move = move or ''
                        expected = (ex, ey, args.height + ez)
                        if index != previous_index:
                            if previous_index is not None and segments[previous_index][0] == 'pausa':
                                records.append((segments[previous_index][1], move_direction, move_start, (x, y, z)))
                            if phase == 'mover':
                                move_start = (x, y, z)
                                move_direction = tuple((v > 0) - (v < 0) for v in velocity)
                            previous_index = index
                        # Horizontal velocity with an absolute height target. Pure velocity
                        # commands (send_velocity_world_setpoint with vz = 0) let the drone sink
                        # ~0.12 m/s (2026-12-16 15:04 log). Yaw stays 0 after the estimator
                        # reset, so the body-frame vx/vy here match the world frame.
                        cf.commander.send_hover_setpoint(velocity[0], velocity[1], 0.0, expected[2])
                        if phase != 'mover':
                            thrust_samples.append(state.get('stabilizer.thrust', 0.0))
                        if 'motion.squal' in state:
                            squal_samples.append(state['motion.squal'])
                        vbat_samples.append(vbat)

                    drift = math.hypot(x, y)
                    max_drift = max(max_drift, drift)
                    error = math.hypot(x - expected[0], y - expected[1])
                    if phase != 'takeoff':
                        max_error = max(max_error, error)
                    max_tilt = max(max_tilt, abs(roll), abs(pitch))
                    writer.writerow([f'{t:.3f}', phase, move, f'{x:.3f}', f'{y:.3f}', f'{z:.3f}',
                                     *(f'{e:.3f}' for e in expected), f'{roll:.1f}', f'{pitch:.1f}',
                                     f'{vbat:.2f}', f"{state.get('stabilizer.thrust', 0):.0f}",
                                     state.get('motion.squal', '')])
                    if int(t / 0.5) != int((t - PERIOD) / 0.5):
                        print(f'{phase:7s} {move:9s} t={t:4.1f}s x={x:+.2f} y={y:+.2f} z={z:.2f} '
                              f'err={error:.2f} roll={roll:+.0f} pitch={pitch:+.0f} vbat={vbat:.2f}')
                    if abs(roll) > MAX_TILT_DEG or abs(pitch) > MAX_TILT_DEG:
                        cf.commander.send_stop_setpoint()
                        reason = 'inclinacion excesiva: motores cortados'
                        phase = 'cut'
                        break
                    if drift > max_drift_m:
                        reason = f'deriva {drift:.2f} m > {max_drift_m:.2f} m'
                        break
                    if phase != 'takeoff' and error > MAX_DRIFT_M:
                        reason = f'se aparto {error:.2f} m de la trayectoria'
                        break
                    if phase != 'takeoff' and not 0.1 <= z <= z_ceiling:
                        reason = f'altura fuera de rango ({z:.2f} m)'
                        break
                    time.sleep(PERIOD)
            except KeyboardInterrupt:
                reason = 'Ctrl+C'

            if phase != 'cut' and not lost['flag']:
                print('Aterrizando...')
                z_now = state.get('stateEstimate.z', args.height)
                for i in range(30):
                    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, max(0.0, z_now * (1 - i / 25)))
                    time.sleep(0.1)
            cf.commander.send_stop_setpoint()
            cf.commander.send_notify_setpoint_stop()
            cf.supervisor.send_arming_request(False)
            cfg.stop()
            extra.stop()

    if args.pattern:
        summary = write_calibration(calibration_path, args, records, thrust_samples, squal_samples,
                                    vbat_samples, max_tilt, max_error, reason)
        print('\nMovimiento   ordenado  medido  ratio  error cruzado')
        for m in summary['movimientos']:
            print(f"{m['movimiento']:11s} {m['ordenado_m']:+.2f} m  {m['medido_m']:+.2f} m  "
                  f"{m['ratio']:4.2f}   {m['error_cruzado_m']:.2f} m")
        print(f"Empuje medio en hover: {summary['empuje_hover_medio']}  squal medio: {summary['squal_medio']}  "
              f"error de seguimiento max: {summary['error_seguimiento_max_m']} m")
        print(f'Calibracion: {calibration_path}')
        stable = reason == 'tiempo completado' and max_error < 0.3 and len(records) == len(MOVES)
    elif args.circle:
        mean_error = sum(circle_errors) / len(circle_errors) if circle_errors else None
        summary = {
            'fecha': datetime.now().isoformat(timespec='seconds'), 'resultado': reason,
            'plano': args.plane, 'radio_m': args.radius, 'vueltas': args.laps, 'velocidad_m_s': args.speed,
            'altura_m': args.height,
            'error_circulo_medio_m': round(mean_error, 3) if mean_error is not None else None,
            'error_circulo_max_m': round(max(circle_errors), 3) if circle_errors else None,
            'inclinacion_max_deg': round(max_tilt, 1),
            'squal_medio': round(sum(squal_samples) / len(squal_samples)) if squal_samples else None,
            'bateria_v': {'inicio': round(vbat_samples[0], 2), 'fin': round(vbat_samples[-1], 2)}
                         if vbat_samples else None,
        }
        circle_path = log_dir / f'flow_circle_summary_{stamp}.json'
        circle_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f"\nError respecto al circulo: medio {summary['error_circulo_medio_m']} m, "
              f"maximo {summary['error_circulo_max_m']} m. Resumen: {circle_path}")
        stable = reason == 'tiempo completado' and mean_error is not None and mean_error < 0.15
    else:
        stable = reason == 'tiempo completado' and max_drift < 0.3
    verdict = 'ESTABLE' if stable else 'NO ESTABLE'
    print(f'\nFin: {reason}. Deriva maxima {max_drift:.2f} m -> {verdict}. Log: {log_path}')
    return 0 if stable else 2


if __name__ == '__main__':
    sys.exit(main())
