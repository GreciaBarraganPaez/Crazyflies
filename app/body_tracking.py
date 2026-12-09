"""Local pose landmarks mapped into the existing bounded follow workspace."""
import math
from pathlib import Path

MODEL_PATH=Path(__file__).resolve().parents[1]/'models'/'pose_landmarker_lite.task'
TORSO=(11,12,23,24)


def body_position(poses,threshold=.6):
    # Never choose arbitrarily between two visible people.
    if len(poses)!=1 or len(poses[0])!=33:return None
    try:
        torso=[poses[0][i] for i in TORSO]
        if any(not all(math.isfinite(v) for v in (p.x,p.y,p.visibility,p.presence)) or
               not 0<=p.x<=1 or not 0<=p.y<=1 or min(p.visibility,p.presence)<threshold for p in torso):return None
        if abs(torso[0].x-torso[1].x)<.04:return None
        return 1-sum(p.x for p in torso)/4,sum(p.y for p in torso)/4
    except (AttributeError,TypeError,ValueError):return None


class BodyTracker:
    def __init__(self,model=MODEL_PATH):
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self.detector=vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.VIDEO,num_poses=2,
            min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,min_tracking_confidence=.5))

    def detect(self,image,timestamp):
        poses=self.detector.detect_for_video(image,timestamp).pose_landmarks
        return body_position(poses),poses

    def close(self):self.detector.close()
