"""Read the ROS adapter over a WSL child-process pipe and drive the Crazyradio."""

import argparse
from collections import deque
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
# A short gap in the ROS/WSL stream (the clock-sawtooth dropouts) keeps the drone hovering
# in place; only a longer one lands it.
LINK_HOLD_SECONDS = 2.0
HOLD_RESEND_PERIOD = 0.05
# Takeoff and landing use the same low-level hover setpoints as the stable standalone
# flights (flow_hover_test.py): climb at 0.2 m/s, then hold the height before following.
# The high-level takeoff started so slowly that the drone skated on the floor (2026-12-17).
TAKEOFF_SECONDS = 2.0      # 1.5 s climb (0.2 m/s to 0.30 m) + 0.5 s settle
TAKEOFF_CLIMB_SECONDS = 1.5
LAND_SECONDS = 2.0
SETPOINT_PERIOD = 0.05
# Below this height a guard stops the motors instead of 'landing', which would keep
# them spinning on the floor.
GROUND_ABORT_HEIGHT = 0.05
CAN_FLY = 0x008
FLYING = 0x010
ARMED = 0x002
FAULTS = 0x020 | 0x040 | 0x080
SIM_LANDING = {'landing', 'grounded'}
FLOW_DECK_LOG_VARS = ('range.zrange', 'motion.deltaX', 'motion.deltaY')
FLOW_DECK_PARAMS = ('deck.bcFlow2', 'deck.bcFlow')
MAX_HORIZONTAL_DISTANCE = 0.75
BOUNDARY_MARGIN = 0.20
# 2026-12-16 flights: stable at 0.22-0.88 m with a good optical-flow quality (squal ~116).
MAX_ALTITUDE = 0.95
MIN_ALTITUDE = 0.08
# Validated up to 0.20 m/s (ratio commanded/measured 0.9-1.1, tilt under 4 degrees).
MAX_HORIZONTAL_SPEED = 0.20
# Lowest following height target above MIN_ALTITUDE (the low-altitude landing guard).
FOLLOW_MIN_HEIGHT_MARGIN = 0.15
# The adapter derives velocity from raw 50 ms position differences, so the virtual
# drone's quick state changes arrive as steps. Limit how fast the command may change
# (0 -> 0.2 m/s takes 0.4 s); the standalone flights were smooth, ramped commands.
MAX_COMMAND_ACCEL = 0.5
# Scaled mode: the real drone only ever flies inside a 1.5 x 1.5 m box centred on the
# takeoff point (the target is clamped, so it cannot leave it whatever the simulation does).
SCALED_BOX_HALF_SIDE = 0.75
SCALED_BOX_MARGIN = 0.10
# Scaled mode maps the whole simulated swarm around the takeoff point: the formation
# centre (x=0, y=0) lands on the takeoff point and the circle's centre height
# (3.5 m) on SCALED_Z_CENTER, so a scale of 0.25 draws the 19-drone circle
# (radius 2.3 m) as a 0.575 m radius circle between ~0.28 and ~1.43 m, using
# almost the whole 1.5 m box horizontally.
SCALED_VIRTUAL_CENTER = (0.0, 0.0, 3.5)
SCALED_Z_CENTER = 0.85
SCALED_MIN_Z = 0.25
SCALED_MAX_Z = 1.45
SCALED_MAX_ALTITUDE = 1.60
AIRBORNE_PHASES = ('taking_off', 'following', 'landing')
# Before every takeoff the Kalman filter is reset on the ground and must
# converge, so the flight starts from a fresh estimate instead of one that
# drifted (or diverged) while the drone sat still.
PREPARING_PHASES = ('resetting_estimator', 'converging')
ESTIMATOR_RESET_SECONDS = 0.1
ESTIMATOR_CONVERGE_TIMEOUT = 3.0
ESTIMATOR_VARIANCE_SAMPLES = 10
ESTIMATOR_VARIANCE_SPREAD = 0.001
ESTIMATOR_LOG_VARS = ('kalman.varPX', 'kalman.varPY', 'kalman.varPZ')
# On the ground a working flow sensor always reports some pixel noise; all
# zeros for this long means it sees nothing (the 14:25 crash log).
FLOW_ACTIVITY_WINDOW = 1.5
# Following at 0.25 m/s needs well under 10 degrees of tilt. More than this
# means the drone cannot hold itself level (16:23 log: M2/M4 swinging between
# 0 and 58k while it slid along the floor into a wall).
ATTITUDE_LOG_VARS = ('stabilizer.roll', 'stabilizer.pitch')
MAX_FLIGHT_TILT_DEG = 25.0
MAX_GROUND_TILT_DEG = 5.0
# A healthy Flow Deck estimate never moves this far between 100 ms log
# samples; a jump means the estimator diverged and position control would
# chase a fake target (the 2026-12-11 14:25 wall crash).
ESTIMATE_JUMP_DISTANCE = 0.50
ESTIMATE_JUMP_WINDOW = 0.30
# Hover needs roughly 40-45k. Sustained near-maximum thrust without climbing
# means a damaged prop/motor, an empty battery or disabled motors.
THRUST_SATURATION = 60000
THRUST_SATURATION_SECONDS = 1.0
THRUST_SATURATION_MIN_CLIMB = 0.05


class TransportDelay:
    """Extra delay of WSL samples, measured without trusting the two clocks.

    The WSL wall clock is not in step with Windows': on 2026-12-11 the offset
    followed a sawtooth, drifting ~0.6 s over ~32 s before Windows stepped it
    back. The old absolute ``-0.5 <= time.time() - sent_at`` check silently
    dropped ~7 s of samples on every tooth, and a takeoff gesture inside one
    of those gaps never reached the physical drone. The smallest
    ``arrival - sent_at`` in a short window is the current clock offset plus
    the fastest transport; anything above it is real delay. The window is
    short so the drift inside it stays small (~0.04 s).
    """

    WINDOW = 2.0

    def __init__(self):
        self.offsets = deque()

    def measure(self, received, offset):
        self.offsets.append((received, offset))
        while self.offsets[0][0] < received - self.WINDOW:
            self.offsets.popleft()
        return offset - min(value for _, value in self.offsets)


class AdapterProcess:
    def __init__(self, distro):
        self.latest = None
        self.sequence = 0
        self.delay = TransportDelay()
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
                raw_position = data.get('position')
                virtual_position = (None if raw_position is None else
                                    tuple(float(value) for value in raw_position))
                if (not isinstance(state, str) or not isinstance(session, str)
                        or len(velocity) != 3 or not all(math.isfinite(v) for v in velocity)
                        or (virtual_position is not None and
                            (len(virtual_position) != 3 or
                             not all(math.isfinite(v) for v in virtual_position)))
                        or not math.isfinite(sent_at)):
                    continue
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            received = time.monotonic()
            delay = self.delay.measure(received, time.time() - sent_at)
            self.sequence += 1
            self.latest = (self.sequence, received, delay, sent_at, state, session,
                           velocity, virtual_position)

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
    def __init__(self, cf, report, *, max_horizontal_distance=MAX_HORIZONTAL_DISTANCE,
                 boundary_margin=BOUNDARY_MARGIN, max_altitude=MAX_ALTITUDE,
                 min_altitude=MIN_ALTITUDE, max_horizontal_speed=MAX_HORIZONTAL_SPEED,
                 takeoff_height=0.30, takeoff_only=False, scale=None):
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
        self.flow_deck_ready = False
        self.physical_origin = None
        self.flow_deck_sample = None
        self.last_coordinate_log = -math.inf
        self.telemetry_history = deque(maxlen=20)
        self.motor_status = {}
        self.stabilizer_thrust = None
        self.last_motor_log = -math.inf
        self.saturation_start = None
        self.battery = None
        self.flow_history = deque(maxlen=40)
        self.variance_history = deque(maxlen=40)
        self.estimator_variance_available = cf is not None
        self.estimator_reset_at = None
        self.attitude = None  # (time, roll_deg, pitch_deg)
        # Set from the cflib log thread, acted on by tick() in the main loop.
        self.pending_emergency = None
        self.max_horizontal_distance = max_horizontal_distance
        self.boundary_margin = min(boundary_margin, max_horizontal_distance / 2)
        self.max_altitude = max_altitude
        self.min_altitude = min_altitude
        self.max_horizontal_speed = max_horizontal_speed
        self.takeoff_height = takeoff_height
        self.takeoff_only = takeoff_only
        # Absolute height target while following; integrated from the virtual vz.
        self.height_target = None
        self.last_follow_at = None
        self.command_velocity = (0.0, 0.0, 0.0)
        # Scaled mode: real target = anchor + scale * (virtual position - virtual anchor).
        self.scale = scale
        if scale is not None:
            self.max_altitude = max(self.max_altitude, SCALED_MAX_ALTITUDE)
        self.virtual_anchor = None
        self.scaled_target = None
        self.hold_reported = False
        self.last_hold_at = -math.inf
        self.last_setpoint_at = -math.inf
        self.takeoff_started = None
        self.climb_seconds = 1.0
        self.land_from = 0.0
        self.land_started = None

    def supervisor_sample(self, _, data, __):
        sample_time = time.monotonic()
        previous = self.telemetry_history[-1] if self.telemetry_history else None
        try:
            self.telemetry = (sample_time, int(data['supervisor.info']),
                              float(data['stateEstimate.x']), float(data['stateEstimate.y']),
                              float(data['stateEstimate.z']))
            self.telemetry_history.append(self.telemetry)
        except (KeyError, TypeError, ValueError, OverflowError):
            self.telemetry = None
            self.flow_deck_ready = False
            return
        if (previous is not None and self.phase in AIRBORNE_PHASES
                and sample_time - previous[0] <= ESTIMATE_JUMP_WINDOW):
            jump = math.dist(previous[2:5], self.telemetry[2:5])
            if jump > ESTIMATE_JUMP_DISTANCE and self.pending_emergency is None:
                self.pending_emergency = ('estimate_jump', {
                    'jump_m': jump, 'from_m': list(previous[2:5]),
                    'to_m': list(self.telemetry[2:5]),
                })
        try:
            range_z = float(data['range.zrange'])
            delta_x = float(data['motion.deltaX'])
            delta_y = float(data['motion.deltaY'])
            self.flow_deck_ready = (math.isfinite(range_z) and 0 <= range_z <= 4000
                                     and math.isfinite(delta_x) and math.isfinite(delta_y))
            self.flow_deck_sample = sample_time, range_z, delta_x, delta_y
            self.flow_history.append((sample_time, delta_x, delta_y))
        except (KeyError, TypeError, ValueError, OverflowError):
            self.flow_deck_ready = False
            self.flow_deck_sample = None
        try:
            battery = float(data['pm.vbat'])
            self.battery = battery if math.isfinite(battery) else None
        except (KeyError, TypeError, ValueError, OverflowError):
            self.battery = None

    def attitude_sample(self, _, data, __):
        sample_time = time.monotonic()
        try:
            roll, pitch = (float(data[name]) for name in ATTITUDE_LOG_VARS)
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if not (math.isfinite(roll) and math.isfinite(pitch)):
            return
        self.attitude = sample_time, roll, pitch
        if (self.phase in AIRBORNE_PHASES and max(abs(roll), abs(pitch)) > MAX_FLIGHT_TILT_DEG
                and self.pending_emergency is None):
            self.pending_emergency = ('tilt', {
                'roll_deg': roll, 'pitch_deg': pitch, 'motors': dict(self.motor_status),
            })

    def _ground_tilt(self, now):
        attitude = self.attitude
        if attitude is None or now - attitude[0] > LINK_TIMEOUT:
            return None
        return max(abs(attitude[1]), abs(attitude[2]))

    def estimator_sample(self, _, data, __):
        try:
            variances = tuple(float(data[name]) for name in ESTIMATOR_LOG_VARS)
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if all(math.isfinite(value) for value in variances):
            self.variance_history.append((time.monotonic(), *variances))

    def motor_sample(self, _, data, __):
        sample_time = time.monotonic()
        try:
            self.stabilizer_thrust = data.get('stabilizer.thrust')
            self.motor_status = {
                name: data[name] for name in ('motor.m1', 'motor.m2', 'motor.m3', 'motor.m4')
                if name in data
            }
        except (TypeError, ValueError, OverflowError):
            return
        self._check_thrust_saturation(sample_time)
        if (self.phase in AIRBORNE_PHASES
                and sample_time - self.last_motor_log >= 0.20):
            self.last_motor_log = sample_time
            self.report('motor_sample', 'Salida de motores registrada.',
                        supervisor_info=(self.telemetry[1] if self.telemetry else None),
                        attitude_deg=(list(self.attitude[1:]) if self.attitude else None),
                        battery_v=self.battery,
                        stabilizer_thrust=self.stabilizer_thrust,
                        motors=self.motor_status)

    def _check_thrust_saturation(self, sample_time):
        try:
            thrust = float(self.stabilizer_thrust)
        except (TypeError, ValueError):
            thrust = None
        telemetry = self.telemetry
        if (self.phase not in AIRBORNE_PHASES or thrust is None or telemetry is None
                or thrust < THRUST_SATURATION):
            self.saturation_start = None
            return
        altitude = telemetry[4]
        if self.saturation_start is None:
            self.saturation_start = sample_time, altitude
            return
        started, start_altitude = self.saturation_start
        if (sample_time - started >= THRUST_SATURATION_SECONDS
                and altitude - start_altitude < THRUST_SATURATION_MIN_CLIMB
                and self.pending_emergency is None):
            self.pending_emergency = ('thrust_saturated', {
                'thrust': thrust, 'seconds': sample_time - started,
                'altitude_m': altitude, 'motors': dict(self.motor_status),
            })

    def _cut_motors(self):
        if self.cf is not None:
            self.cf.supervisor.send_emergency_stop()
        self.phase = 'inhibited'
        self.enabled = False

    def _fresh_state(self, now):
        sample = self.telemetry
        if (sample and now - sample[0] <= LINK_TIMEOUT
                and len(sample) >= 5 and all(math.isfinite(value) for value in sample[2:5])):
            return sample[1], sample[2], sample[3], sample[4]
        return None

    def _ground_estimate_stable(self, now, since=-math.inf):
        samples = [sample for sample in self.telemetry_history
                    if now - sample[0] <= 1.0 and sample[0] > since]
        if len(samples) < 5:
            return False
        xs = [sample[2] for sample in samples]
        ys = [sample[3] for sample in samples]
        zs = [sample[4] for sample in samples]
        return (max(xs) - min(xs) <= 0.12 and max(ys) - min(ys) <= 0.12
                and max(abs(z) for z in zs) <= 0.15)

    def _flow_active(self, now):
        samples = [sample for sample in self.flow_history
                   if now - sample[0] <= FLOW_ACTIVITY_WINDOW]
        return len(samples) >= 5 and any(dx or dy for _, dx, dy in samples)

    def _estimator_converged(self, since):
        if not self.estimator_variance_available:
            return True
        samples = [sample for sample in self.variance_history if sample[0] > since]
        if len(samples) < ESTIMATOR_VARIANCE_SAMPLES:
            return False
        recent = samples[-ESTIMATOR_VARIANCE_SAMPLES:]
        return all(max(sample[axis] for sample in recent)
                   - min(sample[axis] for sample in recent) < ESTIMATOR_VARIANCE_SPREAD
                   for axis in (1, 2, 3))

    def _preflight_problems(self, now, since=None):
        status = self._fresh_state(now)
        if status is None:
            return ['telemetria_sin_datos']
        info, _, _, z = status
        problems = []
        if not info & CAN_FLY:
            problems.append('supervisor_no_permite_volar')
        if info & (FAULTS | FLYING):
            problems.append('supervisor_con_falla_o_volando')
        if abs(z) > 0.15:
            problems.append('no_esta_en_el_suelo')
        if not self.flow_deck_ready:
            problems.append('flow_deck_sin_datos')
        if not self._flow_active(now):
            problems.append('flujo_optico_sin_movimiento')
        tilt = self._ground_tilt(now)
        if tilt is not None and tilt > MAX_GROUND_TILT_DEG:
            problems.append('superficie_no_nivelada')
        if since is not None:
            if not self._ground_estimate_stable(now, since):
                problems.append('estimacion_inestable')
            if not self._estimator_converged(since):
                problems.append('estimador_sin_converger')
        return problems

    def _reject_takeoff(self, now, problems):
        self.phase = 'idle'
        self.report('takeoff_rejected', 'Despegue rechazado: ' + ', '.join(problems) + '.',
                    problems=problems, supervisor=self._fresh_state(now),
                    battery_v=self.battery)

    def _prepare_takeoff(self, now):
        if self.cf is None:
            self._takeoff(now)
            return
        problems = self._preflight_problems(now)
        if problems:
            self._reject_takeoff(now, problems)
            return
        self.cf.param.set_value('kalman.resetEstimation', '1')
        self.phase = 'resetting_estimator'
        self.deadline = now + ESTIMATOR_RESET_SECONDS
        self.report('estimator_reset', 'Reiniciando el estimador de posicion antes de despegar.',
                    battery_v=self.battery)

    def _advance_preparation(self, now):
        if self.phase == 'resetting_estimator' and now >= self.deadline:
            self.cf.param.set_value('kalman.resetEstimation', '0')
            self.estimator_reset_at = now
            self.phase = 'converging'
            self.deadline = now + ESTIMATOR_CONVERGE_TIMEOUT
        elif self.phase == 'converging':
            problems = self._preflight_problems(now, since=self.estimator_reset_at)
            if not problems:
                self._takeoff(now)
            elif now >= self.deadline:
                self._reject_takeoff(now, problems)

    def _guard_physical_position(self, now):
        status = self._fresh_state(now)
        if status is None:
            self.land(now, 'physical_telemetry_timeout')
            return False
        if self.physical_origin is None:
            self.land(now, 'physical_origin_missing')
            return False
        _, physical_x, physical_y, physical_z = status
        relative_x = physical_x - self.physical_origin[0]
        relative_y = physical_y - self.physical_origin[1]
        horizontal_distance = (math.hypot(relative_x, relative_y) if self.takeoff_only
                               else max(abs(relative_x), abs(relative_y)))
        if horizontal_distance > self.max_horizontal_distance or physical_z > self.max_altitude:
            self.report('physical_boundary_reached', 'Limite fisico alcanzado; aterrizando.',
                        relative_position=[relative_x, relative_y, physical_z])
            self.land(now, 'physical_boundary_reached')
            return False
        return True

    def _takeoff(self, now):
        if self.cf is not None:
            # _preflight_problems() just confirmed fresh telemetry.
            status = self._fresh_state(now)
            # Auto-arming is enabled on many Crazyflies, but the firmware only
            # permits motor output after the supervisor has accepted an arming
            # request. Make that request explicit before the high-level command.
            self.cf.supervisor.send_arming_request(True)
            self.report('arming_requested', 'Armado explicito solicitado al supervisor.',
                        supervisor_info=status[0], armed=bool(status[0] & ARMED))
            self.physical_origin = (status[1], status[2])
            self.saturation_start = None
            self.pending_emergency = None
            self.last_setpoint_at = -math.inf
        self.height_target = self.takeoff_height
        self.last_follow_at = None
        self.command_velocity = (0.0, 0.0, 0.0)
        self.virtual_anchor = None
        self.scaled_target = None
        self.report('takeoff_sent', 'Despegue solicitado por el hub.',
                    target_height_m=self.takeoff_height, takeoff_only=self.takeoff_only)
        self.phase = 'taking_off'
        self.takeoff_started = now
        self.climb_seconds = TAKEOFF_CLIMB_SECONDS
        self.deadline = now + TAKEOFF_SECONDS

    def _log_coordinates(self, now, state, session, velocity, virtual_position,
                         virtual_sent_at):
        if now - self.last_coordinate_log < 0.20:
            return
        self.last_coordinate_log = now
        details = {
            'session': session,
            'sim_state': state,
            'bridge_phase': self.phase,
            'virtual_position_m': list(virtual_position) if virtual_position is not None else None,
            'command_velocity_m_s': list(velocity),
            'virtual_sent_at': virtual_sent_at,
            'battery_v': self.battery,
            'attitude_deg': list(self.attitude[1:]) if self.attitude else None,
        }
        physical = self._fresh_state(now)
        if physical is not None:
            info, x, y, z = physical
            details.update({'physical_position_m': [x, y, z], 'supervisor_info': info})
            if self.physical_origin is not None:
                details['physical_origin_m'] = [self.physical_origin[0], self.physical_origin[1], 0.0]
                details['physical_relative_position_m'] = [
                    x - self.physical_origin[0], y - self.physical_origin[1], z,
                ]
        flow = self.flow_deck_sample
        if flow is not None and now - flow[0] <= LINK_TIMEOUT:
            details['flow_deck'] = {
                'range_z_mm': flow[1], 'delta_x': flow[2], 'delta_y': flow[3],
            }
        self.report('coordinate_sample', 'Muestra ROS/Flow Deck registrada.', **details)

    def on_sample(self, now, state, session, velocity, virtual_position=None,
                  virtual_sent_at=None):
        previous = self.sim_state if now - self.last_sample <= LINK_TIMEOUT else None
        if session != self.session:
            self.land(now, 'simulator_session_changed')
            self.report('virtual_link_ready', 'Estado de cf231 recibido desde WSL.', sim_state=state)
            previous = None
            self.session = session
        self.sim_state, self.last_sample = state, now
        self._log_coordinates(now, state, session, velocity, virtual_position, virtual_sent_at)
        if self.phase in ('taking_off', 'following') and not self._guard_physical_position(now):
            return
        if state in SIM_LANDING:
            self.land(now, 'simulation_landing')
        elif state == 'taking_off' and previous == 'grounded' and self.phase == 'idle' and self.enabled:
            self._prepare_takeoff(now)
        elif self.phase == 'following' and state != 'taking_off':
            status = self._fresh_state(now)
            if status is None or self.physical_origin is None:
                return
            _, physical_x, physical_y, physical_z = status
            relative_x = physical_x - self.physical_origin[0]
            relative_y = physical_y - self.physical_origin[1]
            if physical_z < self.min_altitude:
                self.report('physical_low_altitude', 'Altura fisica demasiado baja; aterrizando.',
                            altitude=physical_z)
                self.land(now, 'physical_low_altitude')
                return
            if self.scale is not None and virtual_position is not None:
                self._follow_scaled(now, virtual_position, relative_x, relative_y)
                return
            vx, vy, vz = velocity
            speed = math.hypot(vx, vy)
            if speed > self.max_horizontal_speed:
                vx, vy = vx * self.max_horizontal_speed / speed, vy * self.max_horizontal_speed / speed
            if (abs(relative_x) >= self.max_horizontal_distance - self.boundary_margin
                    and relative_x * vx > 0):
                vx = 0.0
            if (abs(relative_y) >= self.max_horizontal_distance - self.boundary_margin
                    and relative_y * vy > 0):
                vy = 0.0
            vz = max(-0.25, min(0.25, vz))
            if physical_z >= self.max_altitude - self.boundary_margin and vz > 0:
                vz = 0.0
            # Pure velocity commands (send_velocity_world_setpoint with vz = 0) let
            # the drone sink ~0.12 m/s (2026-12-16 standalone pattern flight and the
            # 2026-12-11 physical_low_altitude landings). Integrate vz into an
            # absolute height target instead, as the stable standalone flights do.
            dt = 0.0 if self.last_follow_at is None else min(now - self.last_follow_at, 0.2)
            self.last_follow_at = now
            step = MAX_COMMAND_ACCEL * dt
            vx, vy, vz = (previous + max(-step, min(step, wanted - previous))
                          for previous, wanted in zip(self.command_velocity, (vx, vy, vz)))
            self.command_velocity = (vx, vy, vz)
            if self.height_target is None:
                self.height_target = self.takeoff_height
            self.height_target = max(self.min_altitude + FOLLOW_MIN_HEIGHT_MARGIN,
                                     min(self.max_altitude - self.boundary_margin,
                                         self.height_target + vz * dt))
            if self.cf is not None:
                # Body-frame vx/vy: yaw is 0 after the pre-takeoff estimator reset
                # and is never commanded, so they match the world frame.
                self.cf.commander.send_hover_setpoint(vx, vy, 0.0, self.height_target)
            if not self.sent_velocity:
                self.report('following', 'Primer comando de velocidad de cf231.', velocity=[vx, vy, vz])
            self.sent_velocity = True

    def _follow_scaled(self, now, virtual_position, relative_x, relative_y):
        """Fly the virtual drone's path shrunk by ``scale`` inside a fixed box.

        The target is an absolute position, so errors do not accumulate, it is clamped
        to the 1.5 x 1.5 m box and it moves at most ``max_horizontal_speed``.
        """
        if self.virtual_anchor is None:
            self.virtual_anchor = tuple(virtual_position)
            self.scaled_target = [relative_x, relative_y, self.takeoff_height]
            self.last_follow_at = now
        dt = min(now - self.last_follow_at, 0.2)
        self.last_follow_at = now
        half = SCALED_BOX_HALF_SIDE - SCALED_BOX_MARGIN
        side, depth, up = [self.scale * (v - c) for v, c in zip(virtual_position, SCALED_VIRTUAL_CENTER)]
        # Audience view: a person standing in front of the drone, facing its nose,
        # sees the swarm like the RViz front view. Screen right (+x) is the drone's
        # left (+y) and screen depth (+y, away from the viewer) is the drone's back (-x).
        offsets = [-depth, side, up]
        goal = [max(-half, min(half, offsets[0])), max(-half, min(half, offsets[1])),
                max(SCALED_MIN_Z, min(SCALED_MAX_Z, SCALED_Z_CENTER + offsets[2]))]
        step_xy = self.max_horizontal_speed * dt
        dx, dy = goal[0] - self.scaled_target[0], goal[1] - self.scaled_target[1]
        distance = math.hypot(dx, dy)
        if distance > step_xy:
            dx, dy = dx * step_xy / distance, dy * step_xy / distance
        step_z = 0.25 * dt
        dz = max(-step_z, min(step_z, goal[2] - self.scaled_target[2]))
        self.scaled_target[0] += dx
        self.scaled_target[1] += dy
        self.scaled_target[2] += dz
        self.height_target = self.scaled_target[2]
        if self.cf is not None:
            self.cf.commander.send_position_setpoint(
                self.physical_origin[0] + self.scaled_target[0],
                self.physical_origin[1] + self.scaled_target[1],
                self.scaled_target[2], 0.0)
        if not self.sent_velocity:
            self.report('following', 'Seguimiento a escala del dron virtual cf231.',
                        scale=self.scale, box_m=2 * SCALED_BOX_HALF_SIDE)
        self.sent_velocity = True

    def _hold_position(self, now, gap):
        """Keep hovering where the drone is while the ROS stream is briefly missing."""
        if not self.hold_reported:
            self.hold_reported = True
            self.report('virtual_link_hold', 'Sin datos de ROS; manteniendo posicion antes de aterrizar.',
                        gap_s=round(gap, 2), max_hold_s=LINK_HOLD_SECONDS)
        self.command_velocity = (0.0, 0.0, 0.0)
        self.last_follow_at = None
        if self.cf is None or now - self.last_hold_at < HOLD_RESEND_PERIOD:
            return
        self.last_hold_at = now
        if self.scale is not None and self.scaled_target is not None and self.physical_origin is not None:
            self.cf.commander.send_position_setpoint(
                self.physical_origin[0] + self.scaled_target[0],
                self.physical_origin[1] + self.scaled_target[1],
                self.scaled_target[2], 0.0)
        else:
            self.cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, self.height_target or self.takeoff_height)

    def _send_takeoff_or_landing_setpoint(self, now):
        """Stream the climb / descent setpoints (20 Hz) while taking off or landing."""
        if self.cf is None or self.phase not in ('taking_off', 'landing'):
            return
        if now - self.last_setpoint_at < SETPOINT_PERIOD:
            return
        if self.phase == 'taking_off':
            if self.takeoff_started is None:
                self.takeoff_started = now
            u = min(1.0, (now - self.takeoff_started) / self.climb_seconds)
            height = self.takeoff_height * u
        else:
            if now >= self.deadline:
                return
            if self.land_started is None:
                self.land_started = now
            u = min(1.0, (now - self.land_started) / LAND_SECONDS)
            height = max(0.0, self.land_from * (1.0 - u))
        self.last_setpoint_at = now
        self.cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, height)

    def _stop_motors(self):
        if self.cf is not None:
            self.cf.commander.send_stop_setpoint()
            self.cf.commander.send_notify_setpoint_stop()
            self.cf.supervisor.send_arming_request(False)

    def land(self, now, reason):
        if self.phase in PREPARING_PHASES:
            # Motors never started: just abandon the takeoff.
            if self.cf is not None and self.phase == 'resetting_estimator':
                self.cf.param.set_value('kalman.resetEstimation', '0')
            self.phase = 'idle'
            self.report('takeoff_cancelled', 'Despegue cancelado antes de encender motores.',
                        reason=reason)
            return
        if self.phase not in ('taking_off', 'following'):
            return
        status = self._fresh_state(now) if self.cf is not None else None
        height = status[3] if status else None
        if (self.cf is not None and self.phase == 'taking_off'
                and height is not None and height < GROUND_ABORT_HEIGHT):
            # Still on the floor: switch the motors off instead of 'landing' on it.
            self._stop_motors()
            self.report('takeoff_aborted_on_ground',
                        'Aun en el suelo; motores apagados en lugar de aterrizar.',
                        reason=reason, altitude=height)
            self.phase = 'landing'
            self.land_from = 0.0
            self.land_started = now
            self.deadline = now
            return
        self.land_from = (height if height is not None and height > 0
                          else (self.height_target or self.takeoff_height))
        self.land_started = now
        self.last_setpoint_at = -math.inf
        self.report('land_sent', 'Aterrizaje solicitado.', reason=reason)
        self.phase = 'landing'
        self.deadline = now + LAND_SECONDS

    def tick(self, now):
        emergency = self.pending_emergency
        if emergency is not None:
            self.pending_emergency = None
            if self.phase in AIRBORNE_PHASES:
                # Landing still flies on the same estimate, so a broken
                # estimate or a drone that cannot lift must stop the motors.
                reason, details = emergency
                self._cut_motors()
                self.report('emergency_auto',
                            'Vuelo anomalo detectado; motores cortados. '
                            'Reinicia el Crazyflie antes de volver a volar.',
                            reason=reason, **details)
                return
        gap = now - self.last_sample
        if gap > LINK_TIMEOUT:
            if self.phase == 'following' and gap <= LINK_HOLD_SECONDS:
                self._hold_position(now, gap)
            else:
                self.land(now, 'virtual_link_timeout')
        else:
            self.hold_reported = False
        if self.phase in PREPARING_PHASES:
            self._advance_preparation(now)
            return
        self._send_takeoff_or_landing_setpoint(now)
        if self.cf is not None and self.phase in ('taking_off', 'following'):
            if self.takeoff_only:
                self._guard_physical_position(now)
            elif self._fresh_state(now) is None:
                self.land(now, 'physical_telemetry_timeout')
        if self.phase == 'taking_off' and now >= self.deadline:
            status = self._fresh_state(now)
            if self.takeoff_only:
                self.land(now, 'takeoff_test_complete')
            elif self.cf is None or (status and status[0] & FLYING and not status[0] & FAULTS):
                self.phase = 'following'
            elif now >= self.deadline + 1.0:
                self.report('takeoff_unconfirmed', 'El supervisor no confirmo vuelo.', supervisor=status)
                self.land(now, 'takeoff_unconfirmed')
        elif self.phase == 'landing' and now >= self.deadline:
            status = self._fresh_state(now)
            if self.cf is None or (status and abs(status[3]) <= 0.10):
                # Our own descent ended on the floor: the firmware keeps FLYING set
                # while setpoints stream, so stop the motors here (seen 2026-12-17).
                self._stop_motors()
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
            self._cut_motors()
            self.report('emergency_sent', 'Parada de emergencia solicitada.')
        elif kind == 'land':
            self.land(now, 'operator')
        elif kind == 'enable' and type(packet.get('value')) is bool:
            self.enabled = packet['value']
            if not self.enabled:
                self.land(now, 'disabled')
        elif kind == 'takeoff':
            self.report('manual_takeoff_ignored', 'El despegue se solicita desde el hub con un dedo.')


def open_radio(stack, uri):
    import cflib.crtp
    from cflib.crazyflie import Crazyflie
    from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

    cflib.crtp.init_drivers()
    link = stack.enter_context(SyncCrazyflie(uri, cf=Crazyflie(rw_cache='./cache')))
    deadline = time.monotonic() + 10.0
    while not link.is_params_updated():
        if not link.is_link_open() or time.monotonic() >= deadline:
            raise RuntimeError('No se pudieron leer los parametros del Crazyflie.')
        time.sleep(0.05)
    return link


def _param_on(cf, name):
    if cf.param.toc.get_element_by_complete_name(name) is None:
        return False
    try:
        return int(cf.param.get_value(name)) != 0
    except (TypeError, ValueError):
        return False


def check_motor_override(cf, report):
    name = 'motorPowerSet.enable'
    if cf.param.toc.get_element_by_complete_name(name) is None:
        report('motor_override_unavailable', f'El firmware no expone {name}.')
        return
    value = int(cf.param.get_value(name))
    report('motor_override_checked', f'{name} = {value}', value=value)
    if value != 0:
        raise RuntimeError(
            'El control manual de motores sigue activo. Apaga y enciende el '
            'Crazyflie y vuelve a comprobar el parametro en tierra.'
        )


def check_self_test(cf, report):
    name = 'system.selftestPassed'
    if cf.param.toc.get_element_by_complete_name(name) is None:
        report('self_test_unavailable', f'El firmware no expone {name}.')
        return
    passed = int(cf.param.get_value(name))
    report('self_test_checked', f'{name} = {passed}', value=passed)
    if passed != 1:
        raise RuntimeError(
            'El autotest del firmware fallo al arrancar: el estabilizador no '
            'corre y los motores no van a responder. Suele ser un deck mal '
            'conectado (pines del Flow Deck). Quita el deck, enciende el '
            'Crazyflie y vuelve a probar.'
        )


def isolate_loco_deck(cf, report):
    """Keep a mounted Loco deck from feeding UWB ranges into the estimator."""
    name = 'loco.fwdToEstimator'
    if not _param_on(cf, 'deck.bcLoco') or cf.param.toc.get_element_by_complete_name(name) is None:
        return
    cf.param.set_value(name, '0')
    report('loco_deck_isolated',
           'Loco deck montado: sus medidas UWB no entran al estimador; solo cuenta el Flow Deck.')


def connect_radio(stack, uri, report, **flight_options):
    from cflib.crazyflie.log import LogConfig

    link = open_radio(stack, uri)
    cf = link.cf
    check_motor_override(cf, report)
    check_self_test(cf, report)
    isolate_loco_deck(cf, report)
    control = FlightControl(cf, report, **flight_options)
    detected_decks = []
    for name in FLOW_DECK_PARAMS:
        if cf.param.toc.get_element_by_complete_name(name) is None:
            continue
        try:
            if int(cf.param.get_value(name)) != 0:
                detected_decks.append(name)
        except (TypeError, ValueError):
            pass
    if not detected_decks:
        raise RuntimeError(
            'El firmware no reconoce un Flow Deck (deck.bcFlow2/deck.bcFlow = 0)'
            + ('. El laser de altura (deck.bcZRanger2) si responde pero la camara '
               'de flujo optico no: el deck esta puesto y falla el contacto de '
               'sus pines.' if _param_on(cf, 'deck.bcZRanger2') else '.'))
    report('flow_deck_detected', 'Flow Deck detectado por el firmware.', decks=detected_decks)
    missing_flow_vars = [name for name in FLOW_DECK_LOG_VARS
                         if cf.log.toc.get_element_by_complete_name(name) is None]
    if missing_flow_vars:
        raise RuntimeError('No se detecto el Flow Deck; faltan variables: '
                           + ', '.join(missing_flow_vars))
    if cf.param.toc.get_element_by_complete_name('commander.enHighLevel') is not None:
        cf.param.set_value('commander.enHighLevel', '1')
    if cf.param.toc.get_element_by_complete_name('stabilizer.estimator') is not None:
        cf.param.set_value('stabilizer.estimator', '2')
    config = LogConfig(name='BridgeSupervisor', period_in_ms=100)
    for name in ('supervisor.info', 'stateEstimate.x', 'stateEstimate.y', 'stateEstimate.z'):
        config.add_variable(name)
    for name in FLOW_DECK_LOG_VARS:
        config.add_variable(name)
    # 24 of the 26 bytes a log block can carry.
    if cf.log.toc.get_element_by_complete_name('pm.vbat') is not None:
        config.add_variable('pm.vbat')
    config.data_received_cb.add_callback(control.supervisor_sample)
    config.error_cb.add_callback(lambda _, error: report('telemetry_error', str(error)))
    cf.log.add_config(config)
    config.start()
    stack.callback(config.stop)
    if all(cf.log.toc.get_element_by_complete_name(name) is not None
           for name in ESTIMATOR_LOG_VARS):
        estimator_config = LogConfig(name='BridgeEstimator', period_in_ms=100)
        for name in ESTIMATOR_LOG_VARS:
            estimator_config.add_variable(name)
        estimator_config.data_received_cb.add_callback(control.estimator_sample)
        estimator_config.error_cb.add_callback(
            lambda _, error: report('estimator_telemetry_error', str(error)))
        cf.log.add_config(estimator_config)
        estimator_config.start()
        stack.callback(estimator_config.stop)
    else:
        control.estimator_variance_available = False
        report('estimator_telemetry_unavailable',
               'El firmware no expone las varianzas del Kalman; solo se revisara la estabilidad.')
    if all(cf.log.toc.get_element_by_complete_name(name) is not None
           for name in ATTITUDE_LOG_VARS):
        attitude_config = LogConfig(name='BridgeAttitude', period_in_ms=50)
        for name in ATTITUDE_LOG_VARS:
            attitude_config.add_variable(name)
        attitude_config.data_received_cb.add_callback(control.attitude_sample)
        attitude_config.error_cb.add_callback(
            lambda _, error: report('attitude_telemetry_error', str(error)))
        cf.log.add_config(attitude_config)
        attitude_config.start()
        stack.callback(attitude_config.stop)
    else:
        report('attitude_telemetry_unavailable',
               'El firmware no expone stabilizer.roll/pitch; sin corte por inclinacion.')
    if cf.param.toc.get_element_by_complete_name('kalman.resetEstimation') is None:
        raise RuntimeError('El firmware no expone kalman.resetEstimation.')
    motor_names = [name for name in ('stabilizer.thrust', 'motor.m1', 'motor.m2', 'motor.m3', 'motor.m4')
                   if cf.log.toc.get_element_by_complete_name(name) is not None]
    if motor_names:
        motor_config = LogConfig(name='BridgeMotors', period_in_ms=100)
        for name in motor_names:
            motor_config.add_variable(name)
        motor_config.data_received_cb.add_callback(control.motor_sample)
        motor_config.error_cb.add_callback(lambda _, error: report('motor_telemetry_error', str(error)))
        cf.log.add_config(motor_config)
        motor_config.start()
        stack.callback(motor_config.stop)
        report('motor_telemetry_configured', 'Telemetria de thrust/motores activa.',
               variables=motor_names)
    else:
        report('motor_telemetry_unavailable',
               'El firmware no expone variables de thrust/motores.')
    report('connected', f'Crazyflie connected: {uri}', uri=uri)
    return control, link


def run_bridge(distro, uri, port, dry_run, report, **flight_options):
    sequence = 0
    last_rejection_report = -math.inf
    with ExitStack() as stack:
        if dry_run:
            control, link, local = FlightControl(None, report, **flight_options), None, None
        else:
            local = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                local.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            local.bind(('127.0.0.1', port))
            local.setblocking(False)
            control, link = connect_radio(stack, uri, report, **flight_options)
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
                    (sequence, received, delay, sent_at, state, session,
                     velocity, virtual_position) = sample
                    if now - received <= LINK_TIMEOUT and delay <= LINK_TIMEOUT:
                        control.on_sample(now, state, session, velocity,
                                          virtual_position, sent_at)
                    elif now - last_rejection_report >= 2.0:
                        # Never drop the virtual link silently again.
                        last_rejection_report = now
                        report('virtual_sample_rejected',
                               'Muestra de WSL descartada por retraso.',
                               sim_state=state, age_s=now - received, delay_s=delay,
                               clock_offset_s=time.time() - sent_at)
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
    parser.add_argument('--distro')
    parser.add_argument('--port', type=int, default=5060)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--dry-run', action='store_true', help='Use live ROS input with no radio or motors')
    modes.add_argument('--check-motor-override', action='store_true',
                       help='Read the motor override parameter without sending flight commands or starting ROS')
    parser.add_argument('--scale', type=float, default=None,
                        help='Follow the virtual drone shrunk by this factor (e.g. 0.25) inside a 1.5 x 1.5 m box')
    parser.add_argument('--safe-test', action='store_true',
                        help='Test takeoff and landing without forwarding ROS velocities')
    args = parser.parse_args()
    if not args.check_motor_override and not args.distro:
        parser.error('--distro is required for the ROS bridge')
    log_dir = ROOT / 'Hardware_Implementation' / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_prefix = 'motor_preflight' if args.check_motor_override else 'radio_bridge'
    log_path = log_dir / f'{log_prefix}_{datetime.now():%Y%m%d_%H%M%S_%f}.jsonl'
    with log_path.open('w', encoding='utf-8', buffering=1) as log:
        log_lock = threading.Lock()

        def report(event, message, **details):
            with log_lock:
                log.write(json.dumps({'time': time.time(), 'event': event,
                                      'dry_run': args.dry_run, 'message': message, **details}) + '\n')
                print(message, flush=True)

        print(f'Log: {log_path}', flush=True)
        try:
            if args.check_motor_override:
                with ExitStack() as stack:
                    check_motor_override(open_radio(stack, args.uri).cf, report)
                return 0
            # Standalone flights drifted up to ~8 cm on the floor while spinning up.
            options = ({'max_horizontal_distance': 0.25, 'max_altitude': 0.35,
                        'takeoff_height': 0.20, 'takeoff_only': True}
                       if args.safe_test else {})
            if args.scale is not None:
                if not 0.05 <= args.scale <= 1.0:
                    parser.error('--scale must be between 0.05 and 1.0')
                options = {**options, 'scale': args.scale}
            run_bridge(args.distro, args.uri, args.port, args.dry_run, report, **options)
        except KeyboardInterrupt:
            return 0
        except Exception as error:
            report('bridge_error', str(error))
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
