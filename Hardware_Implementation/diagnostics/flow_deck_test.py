"""Flow Deck diagnostic. Sends no flight commands."""

import argparse
from contextlib import contextmanager
import csv
from datetime import datetime
import math
from pathlib import Path
import queue
import sys
from threading import Event
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig

SAMPLE_TIMEOUT_S = 3.0


POSITION_FIELDS = (
    ('x_m', 'stateEstimate.x'),
    ('y_m', 'stateEstimate.y'),
    ('z_m', 'stateEstimate.z'),
    ('range_mm', 'range.zrange'),
)
FLOW_FIELDS = (('flow_delta_x', 'motion.deltaX'), ('flow_delta_y', 'motion.deltaY'))
ATTITUDE_FIELDS = (('roll_deg', 'stabilizer.roll'), ('pitch_deg', 'stabilizer.pitch'))


@contextmanager
def open_flow_radio(uri, timeout=15):
    cf = Crazyflie(rw_cache='./cache')
    setup_complete = Event()
    errors = []

    def failed(_uri, reason):
        errors.append(reason)
        setup_complete.set()

    cf.fully_connected.add_callback(lambda _uri: setup_complete.set())
    cf.connection_failed.add_callback(failed)
    # A link can fail after its first reply but before setup completes.
    cf.connection_lost.add_callback(failed)
    try:
        cf.open_link(uri)
        if not setup_complete.wait(timeout):
            raise TimeoutError('No se completó la conexión de radio dentro del tiempo de espera.')
        if errors:
            raise ConnectionError(f'Falló el enlace de radio durante la conexión: {errors[0]}')
        yield cf
    finally:
        cf.close_link()


def _param_on(cf, name):
    if cf.param.toc.get_element_by_complete_name(name) is None:
        return False
    try:
        return int(cf.param.get_value(name)) != 0
    except (TypeError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', default='radio://0/80/2M/E7E7E7E7E7')
    parser.add_argument('--seconds', type=float, default=15)
    parser.add_argument('--calibration', action='store_true',
                        help='Record position, attitude and optical quality without changing firmware settings')
    args = parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error('--seconds must be a positive, finite value')

    prefix = 'flow_calibration' if args.calibration else 'flow_deck'
    log_path = Path('Hardware_Implementation/logs') / f'{prefix}_{datetime.now():%Y%m%d_%H%M%S}.csv'
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cflib.crtp.init_drivers()
    print(f'Connecting to {args.uri}; Flow Deck diagnostic only. Log: {log_path}', flush=True)
    try:
        with open_flow_radio(args.uri) as cf:
            detected = []
            for name in ('deck.bcFlow2', 'deck.bcFlow'):
                if cf.param.toc.get_element_by_complete_name(name) is None:
                    continue
                try:
                    if int(cf.param.get_value(name)) != 0:
                        detected.append(name)
                except (TypeError, ValueError):
                    pass
            if not detected:
                raise RuntimeError(
                    'El firmware no reconoce un Flow Deck (deck.bcFlow2/deck.bcFlow = 0)'
                    + ('. El laser de altura (deck.bcZRanger2) si responde pero la camara '
                       'de flujo optico no: el deck esta puesto y falla el contacto de '
                       'sus pines.' if _param_on(cf, 'deck.bcZRanger2') else '.'))
            print(f'Flow Deck detected: {", ".join(detected)}', flush=True)

            cfg = LogConfig(name='FlowDeckDiagnostic', period_in_ms=200)
            if args.calibration:
                fields = POSITION_FIELDS + ATTITUDE_FIELDS
                if cf.log.toc.get_element_by_complete_name('motion.squal') is not None:
                    fields += (('flow_squal', 'motion.squal'),)
                else:
                    print('El firmware no expone motion.squal.', flush=True)
                # Keep the native integer types for range and quality to fit in one packet.
                for _, name in fields:
                    cfg.add_variable(name)
            else:
                cf.param.set_value('stabilizer.estimator', '2')
                fields = POSITION_FIELDS + FLOW_FIELDS
                for _, name in fields:
                    cfg.add_variable(name, 'float')

            samples = queue.Queue()
            cfg.data_received_cb.add_callback(lambda _t, data, _c: samples.put(data))
            cf.connection_lost.add_callback(lambda _uri, reason: samples.put(ConnectionError(reason)))
            cf.log.add_config(cfg)
            with log_path.open('w', newline='', encoding='utf-8') as file:
                writer = csv.writer(file)
                writer.writerow(['time', *(column for column, _ in fields)])
                cfg.start()
                started = time.monotonic()
                while True:
                    try:
                        data = samples.get(timeout=SAMPLE_TIMEOUT_S)
                    except queue.Empty:
                        raise TimeoutError(
                            f'El Crazyflie dejo de enviar datos durante {SAMPLE_TIMEOUT_S:.0f} s. '
                            'Se perdio el radio o el dron se reinicio (deck mal conectado o bateria). '
                            'Apagalo, revisa el Flow Deck y vuelve a probar.') from None
                    if isinstance(data, ConnectionError):
                        raise ConnectionError(f'Se perdio el enlace de radio: {data}')
                    values = {column: data[name] for column, name in fields}
                    writer.writerow([time.time(), *values.values()])
                    file.flush()
                    position = (
                        f"x={values['x_m']:+.3f} m y={values['y_m']:+.3f} m "
                        f"z={values['z_m']:+.3f} m range={values['range_mm']:.0f} mm"
                    )
                    if args.calibration:
                        extra = (f"roll={values['roll_deg']:+.1f}° pitch={values['pitch_deg']:+.1f}° "
                                 f"squal={values.get('flow_squal', 'n/a')}")
                    else:
                        extra = f"flow=({values['flow_delta_x']:.0f},{values['flow_delta_y']:.0f})"
                    print(f'{position} {extra}', flush=True)
                    if time.monotonic() - started >= args.seconds:
                        cfg.stop()
                        return 0
    except KeyboardInterrupt:
        print('Interrumpido con Ctrl+C.', file=sys.stderr)
        return 1
    except Exception as error:
        print(f'Flow Deck diagnostic failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
