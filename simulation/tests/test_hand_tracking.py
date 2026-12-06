"""Follow targets use palm position rather than gesture class or confidence."""
from types import SimpleNamespace
import unittest
from app.hand_tracking import hand_position
from app.hub_input import HubInput


def hand():return [SimpleNamespace(x=.3,y=.4,z=0.) for _ in range(21)]


class HandTrackingTests(unittest.TestCase):
    def test_open_closed_and_different_finger_poses_share_the_same_palm_target(self):
        for value in (0.,.2,.7,1.):
            pose=hand()
            for i in (4,8,12,16,20):pose[i].x=value;pose[i].y=1-value
            self.assertEqual(hand_position([pose]),(.7,.4))

    def test_no_hand_two_hands_and_invalid_palm_pause_tracking(self):
        for hands in ([],[hand(),hand()],[hand()[:10]]):self.assertIsNone(hand_position(hands))
        pose=hand();pose[9].x=float('nan')
        self.assertIsNone(hand_position([pose]))

    def test_target_is_clamped_to_camera_bounds(self):
        pose=hand()
        for point in pose:point.x=-.1;point.y=1.1
        self.assertEqual(hand_position([pose]),(1.,1.))

    def test_follow_ignores_all_pose_commands_except_two_fist_end(self):
        status=dict(session='test',epoch=1,mode='follow',phase='active')
        for label in ('one','peace','three','ok','palm','fist','moon','helix','clock','arm','uncertain'):
            gate=HubInput(cooldown=0)
            for now in (0.,1.,2.):self.assertIsNone(gate.update(label,now,status))
        gate=HubInput(cooldown=0)
        self.assertIsNone(gate.update('menu',0.,status))
        self.assertEqual(gate.update('menu',1.3,status),'menu')
