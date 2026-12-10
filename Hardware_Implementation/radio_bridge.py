"""Read the ROS adapter over a WSL child-process pipe and drive the Crazyradio."""

import argparse
from contextlib import ExitStack
from datetime import datetime
import json
import math
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time


ROOT = Path(__file__).resolve().parents[1]
LINK_TIMEOUT = 0.5
TAKEOFF_SECONDS = 2.0
LAND_SECONDS = 2.0
CAN_FLY = 0x008
FLYING = 0x010
FAULTS = 0x020 | 0x040 | 0x080
SIM_LANDING = {'landing', 'grounded'}


class AdapterProcess:
    def __init__(self, distro):
        self.latest = None
        self.sequence = 0
        self.child = subprocess.Popen(
            ['wsl.exe', '--distribution', distro, '--cd', str(ROOT), '--exec',
             'bash', '-c', 'source /opt/ros/jazzy/setup.bash && '
             'exec python3 -u -m Hardware_Implementation.virtual_velocity_adapter '
             '--stream --ros-args -p use_sim_time:=true'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding='utf-8', errors='replace',
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for line in self.child.stdout:
            if not line.startswith('SWARMGESTURE '):
                print(line.strip(), file=sys.stderr, flush=True)
                continue
            try:
                data = json.loads(line[len('SWARMGESTURE '):])
                state, session = data['state'], data['session']
                sent_at = float(data['sent_at'])
                velocity = tuple(float(value) for value in data['velocity'])
                if (not isinstance(state, str) or not isinstance(session, str)
                        or len(velocity) != 3 or not all(math.isfinite(v) for v in velocity)
                        or not math.isfinite(sent_at)):
                    continue
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            self.sequence += 1
            self.latest = self.sequence, sent_at, state, session, velocity

    def close(self):
        self.child.stdin.close()
        try:
            self.child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.child.terminate()
            self.child.wait(timeout=3)
        self.reader.join(timeout=1)
        if not self.reader.is_alive():
            self.child.stdout.close()


class FlightControl:
    def __init__(self, cf, report):
        self.cf = cf  # None in dry-run.
        self.report = report
        self.telemetry = None
        self.phase = 'idle'
        self.enabled = True
        self.last_sample = -math.inf
        self.sim_state = None
        self.session = None
        self.deadline = 0.0
        self.sent_velocity = False

    def supervisor_sample(self, _, data, __):
        self.telemetry = time.monotonic(), int(data['supervisor.info']), float(data['stateEstimate.z'])

    def _fresh_state(self, now):
        sample = self.telemetry
        if sample and now - sample[0] <= LINK_TIMEOUT and math.isfinite(sample[2]):
            return sample[1], sample[2]
        return None

    def _takeoff(self, now):
        if self.cf is not None:
            status = self._fresh_state(now)
            if (status is None or not status[0] & CAN_FLY
                    or status[0] & (FAULTS | FLYING) or abs(status[1]) > 0.15):
                self.report('takeoff_rejected', 'Despegue rechazado por la telemetria del Crazyflie.',
                            supervisor=status)
                return
            self.cf.high_level_commander.takeoff(0.30, TAKEOFF_SECONDS)
        self.report('takeoff_sent', 'Despegue solicitado por el hub.')
        self.phase = 'taking_off'
        self.deadline = now + TAKEOFF_SECONDS

    def on_sample(self, now, state, session, velocity):
        previous = self.sim_state if now - self.last_sample <= LINK_TIMEOUT else None
        if session != self.session:
            self.land(now, 'simulator_session_changed')
            self.report('virtual_link_ready', 'Estado de cf231 recibido desde WSL.', sim_state=state)
            previous = None
            self.session = session
        self.sim_state, self.last_sample = state, now
        if state in SIM_LANDING:
            self.land(now, 'simulation_landing')
        elif state == 'taking_off' and previous == 'grounded' and self.phase == 'idle' and self.enabled:
            self._takeoff(now)
        elif self.phase == 'following' and state != 'taking_off':
            vx, vy, vz = velocity
            speed = math.hypot(vx, vy)
            if speed > 0.5:
                vx, vy = vx * 0.5 / speed, vy * 0.5 / speed
            vz = max(-0.25, min(0.25, vz))
            if self.cf is not None:
                self.cf.commander.send_velocity_world_setpoint(vx, vy, vz, 0.0)
            if not self.sent_velocity:
                self.report('following', 'Primer comando de velocidad de cf231.', velocity=[vx, vy, vz])
            self.sent_velocity = True

    def land(self, now, reason):
        if self.phase not in ('taking_off', 'following'):
            return
        if self.cf is not None:
            if self.sent_velocity:
                self.cf.commander.send_notify_setpoint_stop()
            self.cf.high_level_commander.land(0.04, LAND_SECONDS)
        self.report('land_sent', 'Aterrizaje solicitado.', reason=reason)
        self.phase = 'landing'
        self.deadline = now + LAND_SECONDS

    def tick(self, now):
        if now - self.last_sample > LINK_TIMEOUT:
            self.land(now, 'virtual_link_timeout')
        if self.phase == 'taking_off' and now >= self.deadline:
            status = self._fresh_state(now)
            if self.cf is None or (status and status[0] & FLYING and not status[0] & FAULTS):
                self.phase = 'following'
            elif now >= self.deadline + 1.0:
                self.report('takeoff_unconfirmed', 'El supervisor no confirmo vuelo.', supervisor=status)
                self.land(now, 'takeoff_unconfirmed')
        elif self.phase == 'landing' and now >= self.deadline:
            status = self._fresh_state(now)
            if self.cf is None or (status and abs(status[1]) <= 0.10 and not status[0] & FAULTS):
                if self.cf is not None:
                    self.cf.high_level_commander.stop()
                self.report('land_finished', 'Descenso terminado.')
                self.phase = 'idle'
                self.sent_velocity = False
            elif now >= self.deadline + 2.0:
                self.report('land_unconfirmed', 'Aterrizaje sin confirmar. Revisa el dron.',
                            supervisor=status)
                self.phase = 'inhibited'

    def manual(self, packet, now):
        if not isinstance(packet, dict):
            return
        kind = packet.get('type')
        if kind == 'emergency':
            if self.cf is not None:
                self.cf.supervisor.send_emergency_stop()
            self.phase = 'inhibited'
            self.enabled = False
            self.report('emergency_sent', 'Parada de emergencia solicitada.')
        elif kind == 'land':
            self.land(now, 'operator')
        elif kind == 'enable' and type(packet.get('value')) is bool:
            self.enabled = packet['value']
            if not self.enabled:
                self.land(now, 'disabled')
        elif kind == 'takeoff':
            self.report('manual_takeoff_ignored', 'El despegue se solicita desde el hub con un dedo.')


def connect_radio(stack, uri, report):
    import cflib.crtp
    from cflib.crazyflie import Crazyflie
    from cflib.crazyflie.log import LogConfig
    from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

    cflib.crtp.init_drivers()
    link = stack.enter_context(SyncCrazyflie(uri, cf=Crazyflie(rw_cache='./cache')))
    deadline = time.monotonic() + 10.0
    while not link.is_params_updated():
        if not link.is_link_open() or time.monotonic() >= deadline:
            raise RuntimeError('No se pudieron leer los parametros del Crazyflie.')
        time.sleep(0.05)
    cf = link.cf
    control = FlightControl(cf, report)
    if cf.param.toc.get_element_by_complete_name('commander.enHighLevel') is not None:
        cf.param.set_value('commander.enHighLevel', '1')
    config = LogConfig(name='BridgeSupervisor', period_in_ms=100)
    config.add_variable('supervisor.info')
    config.add_variable('stateEstimate.z')
    config.data_received_cb.add_callback(control.supervisor_sample)
    config.error_cb.add_callback(lambda _, error: report('telemetry_error', str(error)))
    cf.log.add_config(config)
    config.start()
    stack.callback(config.stop)
    report('connected', f'Crazyflie connected: {uri}', uri=uri)
    return control, link


def run_bridge(distro, uri, port, dry_run, report):
    sequence = 0
    with ExitStack() as stack:
        if dry_run:
            control, link, local = FlightControl(None, report), None, None
        else:
            local = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                local.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            local.bind(('127.0.0.1', port))
            local.setblocking(False)
            control, link = connect_radio(stack, uri, report)
        adapter = AdapterProcess(distro)
        stack.callback(adapter.close)
        report('waiting_for_hub', 'Esperando estado del hub y TF de cf231 en WSL.')
        try:
            while True:
                now = time.monotonic()
                if link is not None and not link.is_link_open():
                    raise RuntimeError('Se perdio el enlace Crazyradio.')
                exit_status = adapter.child.poll()
                if exit_status is not None:
                    raise RuntimeError(f'El adaptador WSL termino con codigo {exit_status}.')
                if local is not None:
                    try:
                        raw = local.recv(2048)
                        control.manual(json.loads(raw), now)
                    except (BlockingIOError, ValueError):
                        pass
                # Check before consuming new input so overdue frames do not hide a timeout.
                control.tick(now)
                sample = adapter.latest
                if sample is not None and sample[0] != sequence:
                    sequence, sent_at, state, session, velocity = sample
                    if -0.5 <= time.time() - sent_at <= LINK_TIMEOUT:
                        control.on_sample(now, state, session, velocity)
                time.sleep(0.02)
        finally:
            if link is None or link.is_link_open():
                control.land(time.monotonic(), 'bridge_shutdown')
                # A normal Ctrl+C keeps Crazyradio open until the attempt finishes.
                while control.phase == 'landing' and (link is None or link.is_link_open()):
                    control.tick(time.monotonic())
                    time.sleep(0.05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', required=True)
    parser.add_argument('--distro', required=True)
    parser.add_argument('--port', type=int, default=5060)
    parser.add_argument('--dry-run', action='store_true', help='Use live ROS input with no radio or motors')
    args = parser.parse_args()
    log_dir = ROOT / 'Hardware_Implementation' / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f'radio_bridge_{datetime.now():%Y%m%d_%H%M%S_%f}.jsonl'
    with log_path.open('w', encoding='utf-8', buffering=1) as log:
        log_lock = threading.Lock()

        def report(event, message, **details):
            with log_lock:
                log.write(json.dumps({'time': time.time(), 'event': event,
                                      'dry_run': args.dry_run, 'message': message, **details}) + '\n')
                print(message, flush=True)

        print(f'Log: {log_path}', flush=True)
        try:
            run_bridge(args.distro, args.uri, args.port, args.dry_run, report)
        except KeyboardInterrupt:
            return 0
        except Exception as error:
            report('bridge_error', str(error))
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
