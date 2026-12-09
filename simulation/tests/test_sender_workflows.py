"""Exercise the real webcam loop with scripted input and no camera/network/GUI."""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
import unittest
import numpy as np


class SenderWorkflowTests(unittest.TestCase):
    def run_sender(self,frames,body_points=()):
        # MediaPipe is needed only for these Windows sender integration checks.
        try:import app.gesture_sender as sender
        except ImportError as error:self.skipTest('Webcam dependencies unavailable: '+str(error))
        from app.follow_calibration import CameraRange
        state=SimpleNamespace(index=-1,time=0.)
        views=[];commands=[];tracks=[]
        ground=dict(session='offline',epoch=0,mode='menu',state='grounded',phase='menu',armed=False)
        class Camera:
            def isOpened(self):return True
            def read(self):
                state.index+=1;state.time+=.3
                return True,np.zeros((480,640,3),dtype=np.uint8)
            def release(self):pass
        class Detector:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def detect_for_video(self,*args):
                count=frames[state.index].get('hands',1)
                return SimpleNamespace(hand_landmarks=[
                    [SimpleNamespace(x=.4,y=.4,z=0.) for _ in range(21)] for _ in range(count)])
        class Model:
            classes_=np.array(['one','peace','three','ok','fist','palm'])
            def predict_proba(self,*args):
                probabilities=np.zeros((1,6));label=frames[state.index].get('label','one')
                probabilities[0,list(self.classes_).index(label)]=1.
                return probabilities
        class Features:
            unified=False
            def __init__(self,*args):pass
            def verify(self,*args):pass
            def encode(self,*args):return np.zeros(63)
        class Link:
            pending=None;error=''
            def __init__(self,*args):self.status=ground.copy()
            def tick(self,*args):
                if frames[state.index].get('server_follow'):
                    self.status.update(mode='follow',phase='active',state='following',follow_kind='hand')
            def fresh(self,*args):return True
            def disable(self):self.pending=None
            def command(self,action,*args):
                commands.append(action)
                if action in ('select_follow','select_follow_body','select_follow_demo'):
                    self.status.update(epoch=1,mode='follow',phase='active',state='ready',
                                       follow_kind='demo' if action.endswith('demo') else 'body' if action.endswith('body') else 'hand')
                return True
            def track(self,point,*args):tracks.append(tuple(point))
        class Dashboard:
            page='main'
            def show(self,view,*args):views.append(view)
            def key(self,key):return key
        class Body:
            def __init__(self):self.points=iter(body_points)
            def detect(self,*args):return next(self.points,None),[]
            def close(self):pass
        class Socket:
            def close(self):pass
            def sendto(self,*args):raise AssertionError('No real network access is allowed')
        pair=dict(model=SimpleNamespace(classes_=np.array(['heart','unknown'])),
                  feature_columns=sender.PAIR_FEATURE_COLUMNS,normalization=sender.PAIR_NORMALIZATION)
        primary=dict(model=Model(),feature_columns=[])
        import sys
        with ExitStack() as stack:
            replacements=[
                (sys,'argv',['sender','--hub','--send','--host','127.0.0.1']),
                (sender,'discover_host',lambda *args:'127.0.0.1'),
                (sender,'LandmarkModelFeatures',Features),(sender,'HubLink',Link),
                (sender,'HubDashboard',Dashboard),(sender,'BodyTracker',Body),
                (sender.time,'monotonic',lambda:state.time),
                (sender.socket,'socket',lambda *args:Socket()),
                (sender.cv2,'VideoCapture',lambda *args:Camera()),
                (sender.cv2,'waitKey',lambda *args:frames[state.index].get('key',255)),
                (sender.cv2,'destroyAllWindows',lambda:None),
                (sender.vision.HandLandmarker,'create_from_options',lambda *args:Detector()),
                (sender.CameraRange,'load',lambda:CameraRange(.2,.8,.2,.8))]
            for owner,name,value in replacements:stack.enter_context(patch.object(owner,name,value))
            stack.enter_context(patch.object(sender.joblib,'load',side_effect=[primary,pair]))
            sender.main()
        return commands,tracks,views

    def test_practice_never_sends_gesture_or_tracking_commands_even_when_e_is_pressed(self):
        frames=[dict(key=ord('p'))]+[dict(label='peace')]*5+[dict(label='three')]*5
        frames += [dict(key=ord('e')),dict(key=ord('p'))]+[dict(label='one')]*4+[dict(key=ord('q'))]
        commands,tracks,views=self.run_sender(frames)
        self.assertEqual(commands,['land'])  # Explicit Q retains its final landing request.
        self.assertEqual(tracks,[])
        self.assertTrue(any(view.practice for view in views))
        self.assertTrue(all(not view.enabled for view in views))

    def test_body_selection_does_not_take_off_until_the_submenu_choice(self):
        frames=[dict(key=ord('e'))]+[dict(label='three')]*4+[dict(label='peace')]*5
        frames += [dict(label='fist',hands=0)]*4+[dict(key=ord('q'),hands=0)]
        commands,tracks,views=self.run_sender(frames,body_points=[(.3,.4),None,(.6,.5)])
        self.assertEqual(commands,['select_follow_body','land'])
        self.assertTrue(any(view.follow_choice for view in views))
        self.assertEqual(tracks,[(.3,.4),(.6,.5)])  # Body bypasses personal hand calibration.
        self.assertTrue(any(view.follow_target=='body' for view in views))

    def test_server_change_cancels_practice_without_enabling_live_controls(self):
        commands,tracks,views=self.run_sender([dict(key=ord('p')),dict(server_follow=True),dict(key=ord('q'))])
        self.assertEqual(commands,['land']);self.assertEqual(tracks,[])
        self.assertFalse(views[-1].practice);self.assertFalse(views[-1].enabled)

    def test_hand_choice_keeps_calibration_and_tracks_a_single_fist(self):
        frames=[dict(key=ord('e'))]+[dict(label='three')]*4+[dict(label='one')]*5
        frames += [dict(label='fist')]*4+[dict(key=ord('q'))]
        commands,tracks,views=self.run_sender(frames)
        self.assertEqual(commands,['select_follow','land'])
        self.assertTrue(tracks)
        for x,y in tracks:
            self.assertAlmostEqual(x,2/3);self.assertAlmostEqual(y,1/3)

    def test_two_fists_still_ends_body_following_in_the_actual_sender_loop(self):
        frames=[dict(key=ord('e'))]+[dict(label='three')]*4+[dict(label='peace')]*5
        frames += [dict(label='fist',hands=2)]*6+[dict(key=ord('q'))]
        commands,tracks,views=self.run_sender(frames)
        self.assertEqual(commands,['select_follow_body','menu','land'])

    def test_3d_demo_selection_never_streams_camera_steering(self):
        frames=[dict(key=ord('e'))]+[dict(label='three')]*4+[dict(label='fist')]*2+[dict(label='three')]*4
        frames += [dict(label='one')]*4+[dict(key=ord('q'))]
        commands,tracks,views=self.run_sender(frames)
        self.assertEqual(commands,['select_follow_demo','land'])
        self.assertEqual(tracks,[])
        self.assertTrue(any(view.follow_target=='demo' for view in views))
