import unittest
from types import SimpleNamespace
from app.body_tracking import body_position
from app.gesture_practice import GesturePractice,practice_allowed
from app.follow_selection import FollowSelection
from app.hub_input import HubInput
from app.hub_dashboard import panel_state,render_panel


def ground():return dict(session='server',epoch=0,mode='menu',state='grounded',phase='menu',armed=False)
def pose():
    points=[SimpleNamespace(x=.4,y=.5,visibility=.95,presence=.95) for _ in range(33)]
    points[11].x=.3;points[12].x=.5
    return points


class BodyTests(unittest.TestCase):
    def test_torso_center_is_mirrored_and_independent_of_fingers(self):
        points=pose()
        self.assertAlmostEqual(body_position([points])[0],.6)
        self.assertEqual(body_position([points])[1],.5)
        points[15].x=0.;points[16].x=1.
        self.assertAlmostEqual(body_position([points])[0],.6)

    def test_no_body_multiple_people_and_unreliable_torso_pause(self):
        for poses in ([],[pose(),pose()],[pose()[:20]]):self.assertIsNone(body_position(poses))
        for key,value in (('visibility',.2),('presence',.2),('x',float('nan')),('y',1.1)):
            p=pose();setattr(p[11],key,value)
            self.assertIsNone(body_position([p]))

    def test_motion_changes_the_body_target(self):
        p=pose();before=body_position([p])
        for i in (11,12,23,24):p[i].x+=.1;p[i].y-=.2
        after=body_position([p])
        self.assertAlmostEqual(after[0],before[0]-.1)
        self.assertAlmostEqual(after[1],before[1]-.2)


class PracticeTests(unittest.TestCase):
    def test_practice_only_starts_with_fresh_ground_menu(self):
        practice=GesturePractice()
        for status in (None,dict(ground(),mode='follow'),dict(ground(),state='landing'),dict(ground(),armed=True)):
            self.assertFalse(practice.start(status))
        self.assertTrue(practice.start(ground()))
        practice.guard(None);self.assertFalse(practice.active)

    def test_practice_recognizes_formations_and_reserved_exit_locally(self):
        practice=GesturePractice();practice.start(ground())
        for t in (0.,.8):practice.update('peace',t)
        self.assertIn('Heart',practice.recognized)
        for t in (1.,2.3):practice.update('menu',t)
        self.assertIn('Two-fist',practice.recognized)
        self.assertTrue(practice.active)  # It does not land or change modes.
        self.assertEqual(practice.context,'formations')

    def test_menu_practice_reports_selection_without_changing_context(self):
        p=GesturePractice();p.start(ground());p.choose('menu')
        for t in (0.,.8):p.update('three',t)
        self.assertIn('Follow',p.recognized)
        self.assertEqual(p.context,'menu')

    def test_practice_ui_cannot_enable_sending_and_exposes_exit(self):
        p=GesturePractice();p.start(ground())
        view=panel_state(ground(),False,HubInput(),0.,practice=p)
        self.assertTrue(view.practice);self.assertIn('Practice',view.title)
        _,buttons=render_panel(view)
        self.assertNotIn(ord('e'),{key for _,key in buttons})
        self.assertIn(ord('p'),{key for _,key in buttons})


class FollowChoiceTests(unittest.TestCase):
    def test_choice_is_local_and_cancelled_when_server_context_changes(self):
        choice=FollowSelection();self.assertTrue(choice.open(ground()))
        self.assertEqual(choice.status(ground())['phase'],'choose_follow')
        choice.guard(dict(ground(),epoch=1));self.assertFalse(choice.active)
        self.assertFalse(choice.open(dict(ground(),mode='follow',state='following')))

    def test_one_and_two_fingers_have_meaning_only_in_follow_submenu(self):
        selection=FollowSelection();selection.open(ground());status=selection.status(ground())
        for label,event in (('one','select_follow'),('peace','select_follow_body')):
            gate=HubInput(cooldown=0)
            self.assertIsNone(gate.update(label,0.,status))
            self.assertEqual(gate.update(label,.8,status),event)
        gate=HubInput(cooldown=0);status=dict(ground(),mode='follow',phase='active')
        for t in (0.,1.):self.assertIsNone(gate.update('peace',t,status))

    def test_body_follow_instructions_do_not_require_a_visible_hand(self):
        s=dict(ground(),mode='follow',phase='active',state='following',follow_kind='body',follow={'state':'tracking'})
        view=panel_state(s,True,HubInput(),0.,hand_count=0,tracked=True)
        self.assertEqual(view.gesture,'Body tracked')
        self.assertIn('body',view.title)
        self.assertIn('torso',view.detail)
