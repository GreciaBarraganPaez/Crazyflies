import unittest
from unittest.mock import Mock, call

from Hardware_Implementation.radio_bridge import CAN_FLY, FLYING, FlightControl


class FlightControlTests(unittest.TestCase):
    def setUp(self):
        self.cf = Mock()
        self.report = Mock()
        self.control = FlightControl(self.cf, self.report)

    def sample(self, at, state):
        self.control.on_sample(at, state, 'hub-session', (0.1, 0.0, 0.1))

    def test_midflight_attach_waits_for_a_new_takeoff(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0)
        self.sample(0.0, 'taking_off')
        self.sample(0.1, 'showing')
        self.cf.high_level_commander.takeoff.assert_not_called()
        self.sample(0.2, 'grounded')
        self.sample(0.3, 'taking_off')
        self.cf.high_level_commander.takeoff.assert_called_once_with(0.30, 2.0)

    def test_velocity_waits_for_confirmed_takeoff_and_landing_releases_priority(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        self.sample(0.2, 'ready')
        self.cf.commander.send_velocity_world_setpoint.assert_not_called()
        self.sample(2.0, 'ready')
        self.control.telemetry = (2.1, CAN_FLY | FLYING, 0.30)
        self.control.tick(2.2)
        self.sample(2.21, 'showing')
        self.sample(2.3, 'landing')
        self.assertEqual(self.cf.mock_calls, [
            call.high_level_commander.takeoff(0.30, 2.0),
            call.commander.send_velocity_world_setpoint(0.1, 0.0, 0.1, 0.0),
            call.commander.send_notify_setpoint_stop(),
            call.high_level_commander.land(0.04, 2.0),
        ])
        self.control.telemetry = (4.4, CAN_FLY, 0.04)
        self.control.tick(4.4)
        self.cf.high_level_commander.stop.assert_called_once_with()

    def test_watchdog_and_emergency_prevent_resuming_old_flight(self):
        self.control.telemetry = (0.0, CAN_FLY, 0.0)
        self.sample(0.0, 'grounded')
        self.sample(0.1, 'taking_off')
        self.control.tick(0.7)
        self.cf.high_level_commander.land.assert_called_once_with(0.04, 2.0)
        self.control.manual({'type': 'emergency'}, 0.8)
        self.sample(0.9, 'grounded')
        self.sample(1.0, 'taking_off')
        self.cf.supervisor.send_emergency_stop.assert_called_once_with()
        self.cf.high_level_commander.takeoff.assert_called_once_with(0.30, 2.0)


if __name__ == '__main__':
    unittest.main()
