import math
import unittest
from unittest.mock import Mock, call, patch

from Hardware_Implementation.radio_bridge import (
    CAN_FLY, FLYING, FlightControl, TransportDelay, check_motor_override,
    check_self_test, isolate_loco_deck,
)


class FlightControlTests(unittest.TestCase):
    def setUp(self):
        self.cf = Mock()
        self.report = Mock()
        self.control = FlightControl(self.cf, self.report)
        self.control.flow_deck_ready = True
        self.control.telemetry_history.extend([
            (i * 0.1, CAN_FLY, 0.0, 0.0, 0.0) for i in range(10)
        ])
        self.control.flow_history.extend([(i * 0.1, 1.0, -2.0) for i in range(10)])

    def landed_events(self):
        return [c.args[0] for c in self.report.call_args_list
                if c.args and c.args[0] in ('land_sent', 'takeoff_aborted_on_ground')]

    def sample(self, at, state):
        self.control.on_sample(at, state, 'hub-session', (0.1, 0.0, 0.1))

    def ground(self, at, x=0.0, y=0.0, variance=1e-4, flow=(1.0, -2.0)):
        self.control.telemetry = (at, CAN_FLY, x, y, 0.0)
        self.control.telemetry_history.append(self.control.telemetry)
        self.control.variance_history.append((at, variance, variance, variance))
        self.control.flow_history.append((at, *flow))

    def finish_preparation(self, start, **ground):
        """Release the Kalman reset and feed a converged estimate; returns takeoff time."""
        self.control.tick(start + 0.1)
        self.assertEqual(self.control.phase, 'converging')
        for i in range(1, 11):
            self.ground(start + 0.1 + i * 0.05, **ground)
        self.control.last_sample = start + 0.6
        self.control.tick(start + 0.65)
        return start + 0.65

    def test_midflight_attach_waits_for_a_new_takeoff(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'taking_off')
        self.sample(0.1, 'showing')
        self.cf.param.set_value.assert_not_called()
        self.sample(0.2, 'grounded')
        self.sample(0.3, 'taking_off')
        self.cf.high_level_commander.takeoff.assert_not_called()
        self.finish_preparation(0.3)
        self.cf.supervisor.send_arming_request.assert_called_once_with(True)
        self.assertEqual(self.control.phase, 'taking_off')

    def test_velocity_waits_for_confirmed_takeoff_and_landing_releases_priority(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        t = self.finish_preparation(0.1)
        self.sample(t + 0.05, 'ready')
        self.cf.commander.send_hover_setpoint.assert_not_called()
        self.control.telemetry = (t + 2.0, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.sample(t + 1.9, 'ready')
        self.control.tick(t + 2.1)
        self.sample(t + 2.11, 'showing')
        self.sample(t + 2.2, 'landing')
        self.assertEqual(self.cf.mock_calls[:3], [
            call.param.set_value('kalman.resetEstimation', '1'),
            call.param.set_value('kalman.resetEstimation', '0'),
            call.supervisor.send_arming_request(True),
        ])
        # No firmware high-level takeoff/land: everything is streamed hover setpoints.
        self.assertFalse(any('high_level_commander' in str(c) for c in self.cf.mock_calls))
        heights = [c.args[3] for c in self.cf.commander.send_hover_setpoint.call_args_list]
        self.assertTrue(all(b >= a for a, b in zip(heights, heights[1:])))  # climb only
        self.assertAlmostEqual(heights[-1], 0.30)
        self.assertEqual(self.control.phase, 'landing')
        self.assertEqual(self.landed_events(), ['land_sent'])
        self.cf.commander.send_hover_setpoint.reset_mock()
        for i in range(1, 8):
            self.control.tick(t + 2.2 + i * 0.25)
        down = [c.args[3] for c in self.cf.commander.send_hover_setpoint.call_args_list]
        self.assertTrue(all(b <= a for a, b in zip(down, down[1:])) and down[-1] < 0.1)
        # Once our own descent reaches the floor the motors stop, even though the
        # firmware still reports FLYING while setpoints stream (flight of 2026-12-17).
        self.control.telemetry = (t + 4.3, CAN_FLY | FLYING, 1.1, 2.6, 0.04)
        self.control.tick(t + 4.3)
        self.assertEqual(self.control.phase, 'idle')
        # Landing confirmation must use Z even far from the estimator's X origin.
        self.control.telemetry = (t + 4.4, CAN_FLY, 1.1, 2.6, 0.04)
        self.control.tick(t + 4.4)
        self.cf.commander.send_stop_setpoint.assert_called_once_with()

    def test_following_holds_an_absolute_height_integrated_from_vz(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        t = self.finish_preparation(0.1)
        self.control.telemetry = (t + 2.0, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.sample(t + 1.9, 'ready')
        self.control.tick(t + 2.1)
        self.assertEqual(self.control.phase, 'following')
        heights = []
        for i in range(12):  # vz = +0.1 m/s for 1.1 s at 10 Hz
            now = t + 2.2 + i * 0.1
            self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
            self.sample(now, 'showing')
            heights.append(self.cf.commander.send_hover_setpoint.call_args.args[3])
        self.assertAlmostEqual(heights[0], 0.30)
        self.assertAlmostEqual(heights[-1], 0.405, places=3)  # vz ramps up at 0.5 m/s^2
        self.cf.commander.send_velocity_world_setpoint.assert_not_called()
        # Zero vz keeps the height; a long climb is capped below the altitude limit.
        self.control.height_target = 10.0
        now += 0.1
        self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.control.on_sample(now, 'showing', 'hub-session', (0.0, 0.0, 0.0))
        self.assertAlmostEqual(self.cf.commander.send_hover_setpoint.call_args.args[3], 0.75)

    def test_command_velocity_changes_gradually_when_the_virtual_drone_jumps(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        t = self.finish_preparation(0.1)
        self.control.telemetry = (t + 2.0, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.sample(t + 1.9, 'ready')
        self.control.tick(t + 2.1)
        sent = []
        for i, velocity in enumerate([(0.0, 0.0, 0.0)] * 2 + [(0.2, 0.0, 0.0)] * 12 + [(-0.2, 0.0, 0.0)] * 3):
            now = t + 2.2 + i * 0.05
            self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
            self.control.on_sample(now, 'showing', 'hub-session', velocity)
            sent.append(self.cf.commander.send_hover_setpoint.call_args.args[:2])
        vx = [v for v, _ in sent]
        steps = [abs(b - a) for a, b in zip(vx, vx[1:])]
        self.assertLessEqual(max(steps), 0.5 * 0.05 + 1e-9)  # never faster than 0.5 m/s^2
        self.assertAlmostEqual(vx[2], 0.025)                 # a step to 0.2 starts as a ramp
        self.assertAlmostEqual(max(vx), 0.2)                 # but still reaches the target
        self.assertLess(vx[-1], 0.2)                         # and reverses gradually, not instantly

    def _scaled_following(self, scale=0.25):
        control = FlightControl(self.cf, self.report, scale=scale)
        control.flow_deck_ready = True
        control.telemetry_history.extend([(i * 0.1, CAN_FLY, 5.0, 7.0, 0.0) for i in range(10)])
        control.flow_history.extend([(i * 0.1, 1.0, -2.0) for i in range(10)])
        control.telemetry = (0.0, CAN_FLY, 5.0, 7.0, 0.0)
        control.on_sample(0.0, 'grounded', 's', (0, 0, 0), (3.0, 2.0, 2.7))
        control.on_sample(0.1, 'taking_off', 's', (0, 0, 0), (3.0, 2.0, 2.7))
        # finish the pre-takeoff estimator preparation
        control.tick(0.2)
        for i in range(1, 11):
            at = 0.2 + i * 0.05
            control.telemetry = (at, CAN_FLY, 5.0, 7.0, 0.0)
            control.telemetry_history.append(control.telemetry)
            control.variance_history.append((at, 1e-4, 1e-4, 1e-4))
            control.flow_history.append((at, 1.0, -2.0))
        control.last_sample = 0.8
        control.tick(0.85)
        control.telemetry = (3.0, CAN_FLY | FLYING, 5.0, 7.0, 0.30)
        control.last_sample = 2.9
        control.tick(3.0)
        self.assertEqual(control.phase, 'following')
        return control

    def test_scaled_following_shrinks_motion_and_never_leaves_the_box(self):
        control = self._scaled_following()
        origin = control.physical_origin
        sent = []
        for i in range(400):  # 20 s; the virtual drone flies 8 m away in x, 6 m up
            now = 3.1 + i * 0.05
            progress = min(1.0, i / 100)
            position = (3.0 + 8.0 * progress, 2.0 - 8.0 * progress, 2.7 + 6.0 * progress)
            control.telemetry = (now, CAN_FLY | FLYING, 5.0, 7.0, 0.30)
            control.on_sample(now, 'showing', 's', (0.0, 0.0, 0.0), position)
            sent.append(self.cf.commander.send_position_setpoint.call_args.args)
        self.cf.commander.send_velocity_world_setpoint.assert_not_called()
        for x, y, z, yaw in sent:
            self.assertLessEqual(abs(x - origin[0]), 0.65 + 1e-9)  # 1.5 m box minus 0.10 margin
            self.assertLessEqual(abs(y - origin[1]), 0.65 + 1e-9)
            self.assertTrue(0.25 - 1e-9 <= z <= 1.45 + 1e-9)
        # Rate-limited to 0.20 m/s horizontally between consecutive commands.
        for (x0, y0, *_), (x1, y1, *_) in zip(sent, sent[1:]):
            self.assertLessEqual(math.hypot(x1 - x0, y1 - y0), 0.20 * 0.05 + 1e-9)
        self.assertAlmostEqual(sent[-1][0] - origin[0], 0.65)
        self.assertAlmostEqual(sent[-1][1] - origin[1], 0.65)

    def _settle(self, control, position, start=3.1, seconds=12.0):
        for i in range(int(seconds / 0.05)):
            now = start + i * 0.05
            control.telemetry = (now, CAN_FLY | FLYING, 5.0, 7.0, 0.30)
            control.on_sample(now, 'showing', 's', (0.0, 0.0, 0.0), position)
        x, y, z, _ = self.cf.commander.send_position_setpoint.call_args.args
        origin = control.physical_origin
        return x - origin[0], y - origin[1], z

    def test_scaled_following_draws_the_swarm_circle_around_the_takeoff_point(self):
        # The 19-drone circle (radius 2.3 m around x=0, z=3.5 m) at scale 0.25 becomes a
        # 0.575 m circle centred on the takeoff point at 0.85 m, whatever slot cf231 has.
        control = self._scaled_following(scale=0.25)
        start = 3.1
        # Seen by a person facing the drone's nose: screen right is the drone's +y.
        for virtual, real in (((2.3, 0.0, 3.5), (0.0, 0.575, 0.85)),
                              ((0.0, 0.0, 5.8), (0.0, 0.0, 1.425)),
                              ((-2.3, 0.0, 3.5), (0.0, -0.575, 0.85)),
                              ((0.0, 0.0, 1.2), (0.0, 0.0, 0.275)),
                              ((0.0, 1.0, 3.5), (-0.25, 0.0, 0.85))):
            got = self._settle(control, virtual, start=start)
            start += 12.0
            for g, r in zip(got, real):
                self.assertAlmostEqual(g, r, places=2)

    def _following(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        t = self.finish_preparation(0.1)
        self.control.telemetry = (t + 2.0, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.sample(t + 1.9, 'ready')
        self.control.tick(t + 2.1)
        self.assertEqual(self.control.phase, 'following')
        for i in range(4):
            now = t + 2.2 + i * 0.05
            self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
            self.control.on_sample(now, 'showing', 'hub-session', (0.1, 0.0, 0.0))
        return now

    def test_short_ros_gap_holds_position_and_a_long_one_lands(self):
        last = self._following()
        self.cf.reset_mock()
        for gap in (0.6, 1.0, 1.9):
            now = last + gap
            self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
            self.control.tick(now)
        self.assertEqual(self.landed_events(), [])
        self.assertEqual(self.control.phase, 'following')
        hold = self.cf.commander.send_hover_setpoint.call_args
        self.assertEqual(hold.args[:3], (0.0, 0.0, 0.0))
        self.assertEqual(sum(1 for c in self.report.call_args_list if c.args[0] == 'virtual_link_hold'), 1)
        now = last + 2.2
        self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.control.tick(now)
        self.assertEqual(self.landed_events(), ['land_sent'])
        self.assertEqual(self.control.phase, 'landing')

    def test_following_resumes_from_zero_velocity_after_a_gap(self):
        last = self._following()
        self.control.tick(last + 1.0)
        now = last + 1.1
        self.control.telemetry = (now, CAN_FLY | FLYING, 0.0, 0.0, 0.30)
        self.control.on_sample(now, 'showing', 'hub-session', (0.2, 0.0, 0.0))
        self.assertEqual(self.cf.commander.send_hover_setpoint.call_args.args[0], 0.0)

    def test_watchdog_and_emergency_prevent_resuming_old_flight(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        t = self.finish_preparation(0.1)
        self.control.tick(t + 0.6)
        self.assertEqual(self.landed_events(), ['land_sent'])
        self.control.manual({'type': 'emergency'}, t + 0.7)
        self.sample(t + 0.8, 'grounded')
        self.sample(t + 0.9, 'taking_off')
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()
        self.assertEqual(self.cf.supervisor.send_arming_request.call_args_list[0], call(True))
        self.assertNotIn(call(True), self.cf.supervisor.send_arming_request.call_args_list[1:])

    def start_takeoff(self):
        self.control.telemetry = (0.9, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.9, 'grounded')
        self.sample(1.0, 'taking_off')

    def assert_rejected(self, problem):
        self.cf.high_level_commander.takeoff.assert_not_called()
        self.cf.supervisor.send_arming_request.assert_not_called()
        self.assertEqual(self.control.phase, 'idle')
        event = self.report.call_args
        self.assertEqual(event.args[0], 'takeoff_rejected')
        self.assertIn(problem, event.kwargs['problems'])

    def test_dead_optical_flow_rejects_takeoff_before_touching_the_estimator(self):
        self.control.flow_history.clear()
        self.control.flow_history.extend([(0.5 + i * 0.1, 0.0, 0.0) for i in range(6)])
        self.start_takeoff()
        self.cf.param.set_value.assert_not_called()
        self.assert_rejected('flujo_optico_sin_movimiento')

    def test_takeoff_resets_the_estimator_and_uses_the_fresh_origin(self):
        self.control.battery = 4.1
        self.control.telemetry_history.clear()
        self.control.telemetry_history.extend([(0.5 + i * 0.1, CAN_FLY, 15.6, 8.8, 0.0)
                                               for i in range(5)])
        self.start_takeoff()
        self.cf.param.set_value.assert_called_once_with('kalman.resetEstimation', '1')
        self.assertEqual(self.control.phase, 'resetting_estimator')
        self.finish_preparation(1.0, x=0.01, y=-0.01)
        self.assertEqual(self.control.phase, 'taking_off')
        self.assertEqual(self.control.physical_origin, (0.01, -0.01))

    def test_estimator_that_never_converges_rejects_takeoff(self):
        self.start_takeoff()
        self.control.tick(1.1)
        at = 1.1
        while at < 4.2:
            at += 0.1
            self.ground(at, variance=0.01 * at)  # still shrinking/growing
            self.control.last_sample = at
            self.control.tick(at)
        self.assert_rejected('estimador_sin_converger')

    def test_jumping_estimate_after_reset_rejects_takeoff(self):
        self.start_takeoff()
        self.control.tick(1.1)
        at = 1.1
        while at < 4.2:
            at += 0.1
            self.ground(at, x=3.0 * (round(at * 10) % 2))
            self.control.last_sample = at
            self.control.tick(at)
        self.assert_rejected('estimacion_inestable')

    def test_simulator_landing_during_preparation_cancels_without_motors(self):
        self.start_takeoff()
        self.sample(1.05, 'landing')
        self.assertEqual(self.control.phase, 'idle')
        self.cf.param.set_value.assert_called_with('kalman.resetEstimation', '0')
        self.cf.high_level_commander.takeoff.assert_not_called()
        self.cf.high_level_commander.land.assert_not_called()
        self.report.assert_called_with('takeoff_cancelled',
                                       'Despegue cancelado antes de encender motores.',
                                       reason='simulation_landing')

    def test_physical_boundary_lands_before_continuing_outward(self):
        self.control.telemetry = (0.0, CAN_FLY | FLYING, 0.80, 0.0, 0.30)
        self.control.phase = 'following'
        self.control.physical_origin = (0.0, 0.0)
        self.control.last_sample = 0.0
        self.control.session = 'hub-session'
        self.control.on_sample(0.1, 'showing', 'hub-session', (0.2, 0.0, 0.0))
        self.assertEqual(self.landed_events(), ['land_sent'])
        self.assertEqual(self.control.phase, 'landing')

    def test_takeoff_only_lands_on_drift_during_firmware_takeoff(self):
        control = FlightControl(self.cf, self.report, takeoff_only=True, max_horizontal_distance=0.08)
        control.phase = 'taking_off'
        control.deadline = 2.0
        control.physical_origin = (0.0, 0.0)
        control.last_sample = 1.2
        control.telemetry = (1.2, CAN_FLY | FLYING, 0.105, -0.018, 0.003)

        control.tick(1.217)

        # Skating 10 cm on the floor (z = 3 mm): stop the motors, do not 'land'.
        self.assertEqual(control.phase, 'idle')
        self.cf.commander.send_stop_setpoint.assert_called_with()
        self.cf.supervisor.send_arming_request.assert_called_with(False)
        aborted = [c for c in self.report.call_args_list if c.args[0] == 'takeoff_aborted_on_ground']
        self.assertEqual(aborted[0].kwargs['reason'], 'physical_boundary_reached')

    def test_takeoff_only_lands_after_takeoff_instead_of_following_formation(self):
        control = FlightControl(self.cf, self.report, takeoff_only=True, max_horizontal_distance=0.08)
        control.phase = 'taking_off'
        control.deadline = 2.0
        control.physical_origin = (0.0, 0.0)
        control.session = 'hub-session'
        control.last_sample = 2.0
        control.telemetry = (2.0, CAN_FLY | FLYING, 0.0, 0.0, 0.20)

        control.tick(2.0)
        control.on_sample(2.01, 'showing', 'hub-session', (0.1, 0.0, 0.1))

        self.assertEqual(control.phase, 'landing')
        self.assertEqual(self.landed_events(), ['land_sent'])
        # Only the climb setpoint was sent, never a formation-following one.
        self.assertTrue(all(c.args[:3] == (0.0, 0.0, 0.0)
                            for c in self.cf.commander.send_hover_setpoint.call_args_list))

    def feed(self, at, x=0.0, y=0.0, z=0.30, thrust=None, info=CAN_FLY | FLYING):
        with patch('Hardware_Implementation.radio_bridge.time.monotonic', return_value=at):
            self.control.supervisor_sample(None, {
                'supervisor.info': info, 'stateEstimate.x': x, 'stateEstimate.y': y,
                'stateEstimate.z': z, 'range.zrange': z * 1000,
                'motion.deltaX': 1, 'motion.deltaY': 1,
            }, None)
            if thrust is not None:
                self.control.motor_sample(None, {
                    'stabilizer.thrust': thrust, 'motor.m1': thrust, 'motor.m2': thrust,
                    'motor.m3': thrust, 'motor.m4': thrust,
                }, None)

    def airborne(self, phase='following'):
        self.control.telemetry_history.clear()
        self.control.phase = phase
        self.control.physical_origin = (0.0, 0.0)
        self.control.session = 'hub-session'

    def test_estimate_jump_in_flight_cuts_motors_instead_of_landing(self):
        self.airborne()
        self.feed(1.0, x=0.10)
        self.feed(1.1, x=4.32, y=28.0)
        self.control.last_sample = 1.1
        self.control.tick(1.12)
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()
        self.cf.high_level_commander.land.assert_not_called()
        self.assertEqual(self.control.phase, 'inhibited')
        self.assertFalse(self.control.enabled)
        self.assertEqual(self.report.call_args.args[0], 'emergency_auto')
        self.assertEqual(self.report.call_args.kwargs['reason'], 'estimate_jump')

    def test_estimate_jump_during_landing_also_cuts_motors(self):
        self.airborne('landing')
        self.control.deadline = 10.0
        self.feed(1.0, x=0.0)
        self.feed(1.1, x=0.12, y=0.34, z=-0.62)
        self.control.tick(1.12)
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()

    def test_estimate_jump_on_ground_is_left_to_the_takeoff_check(self):
        self.control.telemetry_history.clear()
        self.feed(1.0, x=32.0, z=0.0, info=CAN_FLY)
        self.feed(1.1, x=36.0, z=0.0, info=CAN_FLY)
        self.control.last_sample = 1.1
        self.control.tick(1.12)
        self.cf.supervisor.send_emergency_stop.assert_not_called()

    def test_saturated_thrust_without_climb_cuts_motors(self):
        self.airborne('taking_off')
        self.control.deadline = 10.0
        for i in range(11):
            self.feed(1.0 + i * 0.1, z=0.01, thrust=65535.0)
            self.control.last_sample = 1.0 + i * 0.1
            self.control.tick(1.0 + i * 0.1)
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()
        self.assertEqual(self.report.call_args.kwargs['reason'], 'thrust_saturated')

    def tilt(self, at, roll, pitch=0.0):
        with patch('Hardware_Implementation.radio_bridge.time.monotonic', return_value=at):
            self.control.attitude_sample(None, {'stabilizer.roll': roll,
                                                'stabilizer.pitch': pitch}, None)

    def test_tipping_over_during_takeoff_cuts_motors(self):
        self.airborne('taking_off')
        self.control.deadline = 10.0
        self.tilt(1.0, 8.0)
        self.control.last_sample = 1.0
        self.control.tick(1.0)
        self.cf.supervisor.send_emergency_stop.assert_not_called()
        self.tilt(1.05, -12.0, 27.0)
        self.control.tick(1.06)
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()
        self.assertEqual(self.report.call_args.kwargs['reason'], 'tilt')

    def test_tilted_ground_rejects_takeoff_and_never_cuts_on_the_ground(self):
        self.tilt(0.95, 7.0)
        self.control.telemetry = (0.9, CAN_FLY, 0.0, 0.0, 0.0)
        self.sample(0.9, 'grounded')
        self.sample(1.0, 'taking_off')
        self.cf.supervisor.send_emergency_stop.assert_not_called()
        self.cf.param.set_value.assert_not_called()
        self.assertIn('superficie_no_nivelada', self.report.call_args.kwargs['problems'])

    def test_normal_hover_and_short_thrust_peaks_keep_flying(self):
        self.airborne()
        for i in range(30):
            at = 1.0 + i * 0.1
            thrust = 65535.0 if i % 8 == 0 else 42000.0
            self.feed(at, x=0.01 * i, z=0.30, thrust=thrust)
            self.control.last_sample = at
            self.control.tick(at)
        self.cf.supervisor.send_emergency_stop.assert_not_called()
        self.assertEqual(self.control.phase, 'following')

    def test_motor_override_blocks_startup_without_writing_parameters(self):
        self.cf.param.get_value.return_value = '1'
        with self.assertRaisesRegex(RuntimeError, 'control manual de motores sigue activo'):
            check_motor_override(self.cf, self.report)
        self.cf.param.get_value.assert_called_once_with('motorPowerSet.enable')
        self.cf.param.set_value.assert_not_called()
        self.report.assert_called_once_with(
            'motor_override_checked', 'motorPowerSet.enable = 1', value=1
        )

    def test_disabled_motor_override_allows_startup(self):
        self.cf.param.get_value.return_value = '0'
        check_motor_override(self.cf, self.report)
        self.cf.param.set_value.assert_not_called()

    def test_failed_firmware_self_test_blocks_startup(self):
        self.cf.param.get_value.return_value = '0'
        with self.assertRaisesRegex(RuntimeError, 'autotest del firmware fallo'):
            check_self_test(self.cf, self.report)
        self.cf.param.get_value.assert_called_once_with('system.selftestPassed')
        self.cf.param.set_value.assert_not_called()

    def test_mounted_loco_deck_stops_feeding_the_estimator(self):
        self.cf.param.get_value.return_value = '1'
        isolate_loco_deck(self.cf, self.report)
        self.cf.param.set_value.assert_called_once_with('loco.fwdToEstimator', '0')
        self.assertEqual(self.report.call_args[0][0], 'loco_deck_isolated')

    def test_no_loco_deck_leaves_parameters_alone(self):
        self.cf.param.get_value.return_value = '0'
        isolate_loco_deck(self.cf, self.report)
        self.cf.param.set_value.assert_not_called()
        self.report.assert_not_called()

    def test_passed_firmware_self_test_allows_startup(self):
        self.cf.param.get_value.return_value = '1'
        check_self_test(self.cf, self.report)
        self.report.assert_called_once_with(
            'self_test_checked', 'system.selftestPassed = 1', value=1
        )


class TransportDelayTests(unittest.TestCase):
    def test_wsl_clock_ahead_of_windows_is_not_a_delay(self):
        # 16:16 log: WSL was ~0.5 s ahead and every sample got dropped.
        delay = TransportDelay()
        for i in range(50):
            self.assertAlmostEqual(delay.measure(i * 0.05, -0.50 - (i % 3) * 0.01), 0.0, delta=0.03)

    def test_large_skew_and_sawtooth_drift_still_pass(self):
        # 16:16 log: the offset rose ~0.6 s over ~32 s, then stepped back.
        delay = TransportDelay()
        for i in range(2000):
            at = i * 0.05
            offset = -3.0 + 0.019 * (at % 32.0)
            self.assertLess(delay.measure(at, offset), 0.05)

    def test_real_transport_delay_is_detected(self):
        delay = TransportDelay()
        for i in range(20):
            delay.measure(i * 0.05, -0.5)
        self.assertAlmostEqual(delay.measure(1.05, 0.3), 0.8)

    def test_old_offsets_expire(self):
        delay = TransportDelay()
        delay.measure(0.0, -2.0)
        self.assertAlmostEqual(delay.measure(TransportDelay.WINDOW + 1.0, -0.5), 0.0)


if __name__ == '__main__':
    unittest.main()
