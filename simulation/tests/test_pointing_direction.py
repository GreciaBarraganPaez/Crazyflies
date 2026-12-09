"""Pointing uses finger orientation; translating the hand cannot steer Snake."""
import math
from types import SimpleNamespace
import unittest
from app.pointing_direction import pointing_direction, is_pointing, snake_pose, snake_pointer_kind, menu_pose, PointingSteering
from app.hand_tracking import hand_position
from simulation.core.follow_status import follow_instruction


def hand(direction='up',offset=(.5,.5)):
    points=[(0.,0.) for _ in range(21)]
    points[9]=(0.,.1)
    vector={'up':(0.,-.1),'down':(0.,.1),'left':(.1,0.),'right':(-.1,0.),'diagonal':(.075,-.075)}[direction]
    points[5]=tuple(.5*v for v in vector)
    points[6]=tuple(1.2*v for v in vector)
    points[7]=tuple(1.7*v for v in vector)
    points[8]=tuple(2.2*v for v in vector)
    for i in (12,16,20):points[i]=(.01,.08)
    return [SimpleNamespace(x=x+offset[0],y=y+offset[1],z=0.) for x,y in points]


def thumb(degrees=0,offset=(.5,.5)):
    points=[(0.,0.) for _ in range(21)]
    points[9]=(0.,.1);points[5]=(.03,.07)
    for i in (8,12,16,20):points[i]=(.01,.08)
    points[2]=(0.,.025);points[3]=(0.,-.045);points[4]=(0.,-.145)
    angle=math.radians(degrees);c,s=math.cos(angle),math.sin(angle)
    return [SimpleNamespace(x=offset[0]+c*x-s*y,y=offset[1]+s*x+c*y,z=0.) for x,y in points]


class PointingTests(unittest.TestCase):
    def test_thumb_supports_cardinal_directions_and_never_promotes_to_takeoff(self):
        for angle,direction in ((0,'up'),(90,'left'),(180,'down'),(270,'right')):
            for offset in ((.3,.3),(.7,.6)):
                pose=[thumb(angle,offset)]
                self.assertEqual(snake_pointer_kind(pose),'thumb')
                self.assertEqual(pointing_direction(pose),direction)
                for label in ('fist','palm','one','uncertain'):
                    self.assertEqual(snake_pose(pose,label,ignore_single_fist=True),'uncertain')
                self.assertFalse(is_pointing(pose))
                self.assertEqual(menu_pose(pose,'one'),'uncertain')
                self.assertIsNotNone(hand_position(pose))

    def test_closed_thumb_and_two_hands_do_not_steer(self):
        pose=thumb()
        pose[2]=SimpleNamespace(x=.47,y=.53,z=0.)
        pose[3]=SimpleNamespace(x=.52,y=.53,z=0.)
        pose[4]=SimpleNamespace(x=.57,y=.53,z=0.)
        self.assertIsNone(snake_pointer_kind([pose]))
        self.assertIsNone(pointing_direction([thumb(),thumb()]))
        self.assertEqual(snake_pose([thumb(),thumb()],'menu',ignore_single_fist=True),'menu')

    def test_full_circle_pointing_is_not_a_fist_even_when_model_says_fist(self):
        for degrees in range(0,360,5):
            angle=math.radians(degrees);c,s=math.cos(angle),math.sin(angle)
            rotated=[]
            for point in hand():
                x,y=point.x-.5,point.y-.5
                rotated.append(SimpleNamespace(x=.5+c*x-s*y,y=.5+s*x+c*y,z=0.))
            self.assertTrue(is_pointing([rotated]),degrees)
            self.assertEqual(snake_pose([rotated],'fist'),'one',degrees)
            self.assertEqual(snake_pose([rotated],'palm'),'one',degrees)
            if degrees%90==0:
                self.assertEqual(pointing_direction([rotated]),{0:'up',90:'left',180:'down',270:'right'}[degrees])

    def test_actual_palm_and_two_hand_global_controls_are_preserved(self):
        opened=hand();opened[12].y-=.3
        self.assertEqual(snake_pose([opened],'palm'),'palm')
        self.assertEqual(snake_pose([hand(),hand()],'menu'),'menu')
        self.assertEqual(snake_pose([hand(),hand()],'arm'),'arm')

    def test_single_fist_cannot_reach_the_game_command_gate(self):
        from app.gesture_gate import StableGestureGate
        from app.hand_commands import COMMANDS
        fist=hand()
        for i in (5,6,7,8):fist[i].x=.51;fist[i].y=.58
        gate=StableGestureGate(.7,0,known=COMMANDS)
        for now in (0,1,2):
            effective=snake_pose([fist],'fist',ignore_single_fist=True)
            self.assertEqual(effective,'uncertain')
            self.assertIsNone(gate.accept(effective,now))
        self.assertEqual(snake_pose([fist,fist],'menu',ignore_single_fist=True),'menu')

    def test_cardinal_directions_do_not_depend_on_screen_location(self):
        for direction in ('left','right','up','down'):
            for offset in ((.25,.25),(.5,.5),(.75,.7)):
                self.assertEqual(pointing_direction([hand(direction,offset)]),direction)

    def test_open_hand_bent_index_diagonal_and_two_hands_do_not_turn(self):
        opened=hand();opened[12].y-=.3
        bent=hand();bent[8].x+=.2
        for hands in ([],[opened],[bent],[hand('diagonal')],[hand(),hand()]):
            self.assertIsNone(pointing_direction(hands))
        self.assertTrue(is_pointing([hand('diagonal')]))

    def test_follow_tracks_any_single_hand_and_pauses_with_two_hands(self):
        self.assertIsNotNone(hand_position([hand('left')]))
        self.assertIsNotNone(hand_position([hand('diagonal')]))
        self.assertIsNotNone(hand_position([thumb()]))
        self.assertIsNone(hand_position([hand(),hand()]))

    def test_dwell_loss_change_and_disable_require_a_new_hold(self):
        steering=PointingSteering()
        self.assertIsNone(steering.update('left',0))
        self.assertEqual(steering.update('left',.21),'left')
        self.assertIsNone(steering.update('left',.3))
        self.assertIsNone(steering.update(None,.4))
        self.assertIsNone(steering.update('right',.5))
        self.assertIsNone(steering.update('right',.75,enabled=False))
        self.assertIsNone(steering.update('right',1))
        self.assertEqual(steering.update('right',1.21),'right')

    def test_fast_turn_needs_two_samples_and_brief_uncertainty_never_sends(self):
        steering=PointingSteering()
        self.assertIsNone(steering.update('up',0.))
        self.assertEqual(steering.update('up',.11),'up')
        self.assertIsNone(steering.update(None,.14))
        self.assertIsNone(steering.update('up',.18))
        self.assertEqual(steering.update('up',.27),'up')
        self.assertIsNone(steering.update('right',.3))
        self.assertEqual(steering.update('right',.41),'right')
        self.assertIsNone(steering.update('left',.42,enabled=False))
        self.assertIsNone(steering.update('left',.7))

    def test_follow_instructions_distinguish_ground_arm_takeoff_and_tracking(self):
        status=dict(mode='follow',phase='active',state='grounded',armed=False)
        self.assertIn('Press E',follow_instruction(status,False,0,False))
        self.assertIn('mode-start',follow_instruction(status,True,0,False))
        self.assertIn('mode-start',follow_instruction({**status,'armed':True},True,1,True))
        self.assertIn('Taking off',follow_instruction({**status,'state':'taking_off'},True,1,True))
        self.assertIn('ONE hand',follow_instruction({**status,'state':'ready'},True,2,False))
        self.assertIn('Move',follow_instruction({**status,'state':'following'},True,1,True))
