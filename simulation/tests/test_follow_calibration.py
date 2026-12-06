"""Camera calibration preserves bounded targets and requires deliberate capture."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from app.follow_calibration import CameraRange, CalibrationWizard, calibration_allowed
from simulation.core.follow_motion import camera_target
from simulation.core.follow_status import tracking_state, follow_message


class CalibrationTests(unittest.TestCase):
    def test_comfortable_camera_range_maps_to_the_existing_bounded_workspace(self):
        bounds=CameraRange(.2,.8,.25,.75)
        for value in bounds.map((.5,.5)):self.assertAlmostEqual(value,.5)
        self.assertEqual(camera_target(bounds.map((0,0))),(-3.5,-1.3,4.8))
        self.assertAlmostEqual(camera_target(bounds.map((1,1)))[2],1.8)
        for x in (0,.2,.4,.6,.8,1):
            for y in (0,.25,.5,.75,1):
                target=camera_target(bounds.map((x,y)))
                self.assertTrue(-3.5<=target[0]<=3.5)
                self.assertTrue(1.79<=target[2]<=4.8)
                self.assertEqual(target[1],-1.3)

    def test_invalid_or_tiny_ranges_and_nonfinite_points_are_rejected(self):
        for values in ((.5,.6,0,1),(.8,.2,0,1),(0,1,.8,.2),(-.1,1,0,1),(False,1,0,1)):
            with self.assertRaises(ValueError):CameraRange(*values)
        for point in ((float('nan'),.5),(-.1,.5),(.5,2)):
            with self.assertRaises(ValueError):CameraRange().map(point)

    def test_roundtrip_local_settings_and_unknown_formats(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'local.json'
            self.assertEqual(CameraRange.load(path),CameraRange())
            bounds=CameraRange(.2,.8,.2,.8);bounds.save(path)
            self.assertEqual(CameraRange.load(path),bounds)
            path.write_text(json.dumps(dict(version=9,left=0,right=1,top=0,bottom=1)))
            with self.assertRaises(ValueError):CameraRange.load(path)

    def test_calibration_only_allowed_in_grounded_unarmed_follow_mode(self):
        status=dict(mode='follow',phase='active',state='grounded',armed=False)
        self.assertTrue(calibration_allowed(status))
        self.assertTrue(calibration_allowed(dict(mode='menu',phase='menu',state='grounded',armed=False)))
        for changes in (dict(mode='snake'),dict(state='ready'),dict(armed=True),dict(phase='returning')):
            self.assertFalse(calibration_allowed({**status,**changes}))
        self.assertFalse(calibration_allowed(None))

    def capture(self,wizard,point,start):
        wizard.capture();result=None
        for i in range(10):
            current=wizard.update(point,True,start+i*.1)
            if current is not None:result=current
        return result

    def test_each_edge_needs_explicit_capture_and_tracking_loss_restarts_hold(self):
        wizard=CalibrationWizard()
        self.assertIsNone(wizard.update((.2,.5),True,5))
        self.assertEqual(wizard.values,[])
        wizard.capture()
        for i in range(5):wizard.update((.2,.5),True,i*.1)
        wizard.update(None,False,.5)
        for i in range(5):wizard.update((.2,.5),True,.6+i*.1)
        self.assertEqual(wizard.values,[])
        self.capture(wizard,(.2,.5),2)
        self.assertEqual(len(wizard.values),1)
        self.capture(wizard,(.3,.5),4)
        self.assertEqual(len(wizard.values),1)
        self.assertIn('Range too small',wizard.error)
        self.capture(wizard,(.8,.5),6)
        self.capture(wizard,(.5,.2),8)
        bounds=self.capture(wizard,(.5,.8),10)
        self.assertEqual(bounds,CameraRange(.2,.8,.2,.8))

    def test_moving_hand_does_not_finish_a_capture(self):
        wizard=CalibrationWizard();wizard.capture()
        for i in range(30):wizard.update((.2+(i%2)*.1,.5),True,i*.1)
        self.assertEqual(wizard.values,[])


class FollowFeedbackTests(unittest.TestCase):
    def test_loss_braking_hover_and_resumed_tracking(self):
        self.assertEqual(tracking_state(False,None,0),'idle')
        self.assertEqual(tracking_state(True,.59,.8),'tracking')
        self.assertEqual(tracking_state(True,.6,.8),'braking')
        self.assertEqual(tracking_state(True,1.5,.01),'hover')
        self.assertEqual(tracking_state(True,0,.01),'tracking')
        self.assertIn('HAND LOST',follow_message(dict(state='braking')))
        self.assertIn('HOVER',follow_message(dict(state='hover')))
