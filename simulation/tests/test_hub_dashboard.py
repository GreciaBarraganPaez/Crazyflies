"""The interface reflects flight state and the actual gesture gate, without commands."""
import unittest
from unittest.mock import patch

from app.follow_calibration import CalibrationWizard
from app.hub_dashboard import panel_state, render_panel, HubDashboard
from app.hub_input import HubInput


def status(mode='menu', state='grounded', phase=None):
    return dict(session='test', epoch=1, mode=mode, state=state, armed=False,
                phase=phase or ('menu' if mode=='menu' else 'active'))


class DashboardTests(unittest.TestCase):
    def test_closing_either_native_window_uses_existing_quit_path(self):
        import cv2
        dashboard=HubDashboard.__new__(HubDashboard);dashboard.keys=[]
        for values in ((0,),):
            with patch('cv2.getWindowProperty',side_effect=values):
                self.assertEqual(dashboard.key(255),ord('q'))
        with patch('cv2.getWindowProperty',side_effect=cv2.error('window destroyed')):
            self.assertEqual(dashboard.key(255),ord('q'))

    def test_disconnect_does_not_show_old_mode_or_hold_progress(self):
        gate=HubInput();gate.update('one',0.,status())
        view=panel_state(None,True,gate,.5)
        self.assertFalse(view.connected)
        self.assertEqual((view.mode,view.state,view.progress),('unknown','unknown',0.))
        self.assertFalse(view.can_calibrate)
        self.assertIn('Waiting',view.title)

    def test_menu_progress_comes_from_gate_and_resets_with_pose_loss(self):
        gate=HubInput();s=status()
        gate.update('one',0.,s);gate.update('one',.35,s)
        view=panel_state(s,True,gate,.35,label='one')
        self.assertAlmostEqual(view.progress,.5)
        self.assertIn('One finger',view.hold_text)
        gate.update('no hand',.4,s)
        self.assertEqual(panel_state(s,True,gate,.4).progress,0.)

    def test_two_fists_progress_in_follow_uses_global_timer(self):
        gate=HubInput();s=status('follow','following')
        gate.update('menu',0.,s);gate.update('menu',.6,s)
        view=panel_state(s,True,gate,.6,label='menu',hand_count=2)
        self.assertEqual(view.gesture,'Two fists')
        self.assertAlmostEqual(view.progress,.5)
        self.assertEqual(gate.update('menu',1.21,s),'menu')
        self.assertEqual(panel_state(s,True,gate,1.21,label='menu').progress,1.)

    def test_paused_or_returning_cannot_claim_active_following(self):
        gate=HubInput();s=status('follow','following')
        paused=panel_state(s,False,gate,0.,tracked=True)
        self.assertIn('paused',paused.detail)
        self.assertNotIn('Continuous',paused.hold_text)
        landing=panel_state(status('follow','landing','returning'),True,gate,0.,tracked=True)
        self.assertEqual(landing.title,'Returning and landing')
        self.assertEqual(landing.progress,0.)
        self.assertFalse(landing.can_calibrate)

    def test_follow_pose_and_snake_direction_have_context_specific_guides(self):
        gate=HubInput()
        follow=panel_state(status('follow','following'),True,gate,0.,label='fist',tracked=True,hand_count=1)
        self.assertEqual(follow.gesture,'One hand tracked')
        self.assertEqual(follow.progress,0.)
        self.assertIn('Any hand pose',follow.hints[1])
        snake=panel_state(status('snake','snake'),True,gate,0.,label='one',direction='right')
        self.assertEqual(snake.gesture,'Pointing RIGHT')
        self.assertIn('THUMB',snake.hints[0])

    def test_follow_takeoff_does_not_claim_continuous_tracking(self):
        gate=HubInput();s=status('follow','taking_off');gate.update('uncertain',0.,s)
        view=panel_state(s,True,gate,0.,tracked=True,hand_count=1)
        self.assertEqual(view.title,'Taking off')
        self.assertEqual(view.hold_text,'Wait for takeoff to finish')

    def test_calibration_overrides_guidance_and_only_local_keys_are_clickable(self):
        gate=HubInput();wizard=CalibrationWizard()
        view=panel_state(status(),False,gate,0.,calibration=wizard)
        self.assertEqual(view.title,'Calibrate hand range')
        self.assertIn('SPACE',view.hold_text)
        frame,buttons=render_panel(view,page='details')
        self.assertEqual(frame.shape,(820,1280,3))
        self.assertEqual({key for _,key in buttons},{ord(k) for k in 'mhdcxq '})
        # Mode cards are guidance, not a second way to issue flight commands.
        import cv2
        dashboard=HubDashboard.__new__(HubDashboard)
        dashboard.buttons=render_panel(panel_state(status(),True,gate,0.))[1];dashboard.keys=[]
        dashboard.on_mouse(cv2.EVENT_LBUTTONUP,100,580,0,None)
        self.assertEqual(dashboard.keys,[])
        dashboard.on_mouse(cv2.EVENT_LBUTTONUP,330,780,0,None)
        self.assertEqual(dashboard.keys,[ord('x')])

    def test_active_flight_and_offline_disable_calibration_button(self):
        for s in (None,status('formations','animating')):
            view=panel_state(s,True,HubInput(),0.)
            _,buttons=render_panel(view,page='details')
            self.assertNotIn(ord('c'),{key for _,key in buttons})

    def test_navigation_is_local_and_never_emits_a_command_key(self):
        dashboard=HubDashboard.__new__(HubDashboard)
        dashboard.keys=[];dashboard.page='main';dashboard.angled=False
        with patch('cv2.getWindowProperty',return_value=1):
            for key,page in (('h','help'),('d','details'),('m','main')):
                self.assertEqual(dashboard.key(ord(key)),255)
                self.assertEqual(dashboard.page,page)
            self.assertEqual(dashboard.key(ord('v')),255)
            self.assertTrue(dashboard.angled)
            self.assertEqual(dashboard.key(ord('x')),ord('x'))

    def test_main_has_no_calibration_controls_but_details_does(self):
        view=panel_state(status(),True,HubInput(),0.)
        _,main=render_panel(view);_,details=render_panel(view,page='details')
        self.assertNotIn(ord('c'),{key for _,key in main})
        self.assertIn(ord('c'),{key for _,key in details})


if __name__=='__main__':unittest.main()
