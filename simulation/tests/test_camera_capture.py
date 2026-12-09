import unittest
from unittest.mock import Mock,patch
from app.camera_capture import CameraCapture


class CameraCaptureTests(unittest.TestCase):
    def test_windows_falls_back_when_default_camera_opens_but_has_no_frames(self):
        default=Mock();default.read.return_value=(False,None)
        fallback=Mock();fallback.read.return_value=(True,'frame')
        with patch('app.camera_capture.cv2.VideoCapture',side_effect=[default,fallback]) as factory,patch('app.camera_capture.time.sleep'):
            camera=CameraCapture(0,platform='win32')
            self.assertEqual(camera.read(),(True,'frame'))
            default.release.assert_called_once()
            self.assertEqual(factory.call_count,2)
            camera.release();fallback.release.assert_called_once()

    def test_does_not_replace_a_running_camera_after_tracking_loss(self):
        capture=Mock();capture.read.side_effect=[(True,'frame'),(False,None)]
        with patch('app.camera_capture.cv2.VideoCapture',return_value=capture) as factory:
            camera=CameraCapture(0,platform='win32')
            self.assertEqual(camera.read(),(True,'frame'))
            self.assertEqual(camera.read(),(False,None))
            self.assertEqual(factory.call_count,1)
