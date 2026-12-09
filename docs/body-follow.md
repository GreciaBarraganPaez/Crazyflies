# Hand and body following

Use the normal launcher and click **Start gestures**. From the grounded menu:

1. Hold **three fingers** to open Follow. The drone stays grounded.
2. Change to **one finger for Hand**, **two fingers / peace for Body**, or **three fingers for the RViz 3D demo**.
3. Hold the choice for 0.7 seconds. One drone takes off automatically.
4. Wait for takeoff, then move your hand or torso left/right/up/down.
5. Hold **two fists for 1.2 seconds** to land and return to the menu.

Two fists also cancels the grounded Follow choice. A hand pose held across the
submenu change cannot select the next option immediately. Formations and Snake
keep their existing direct takeoff behavior.

See [the 3D demo](follow-3d.md) for a movable world-frame target with X/Y/Z handles.

## Body mode

Keep one person visible with both shoulders and hips inside the camera image.
Step back if the torso is cropped. Yellow lines mark the detected torso.
The drone follows the midpoint of the shoulders and hips in the mirrored image.
Hands do not need to be visible to follow; hand detection still runs for the
two-fist exit. X remains the keyboard/button end-run control.

Missing, uncertain or multiple bodies stop new targets, so the existing follow
runtime slows to a hover. Showing one clearly visible body resumes following.
Body following uses the full frame and ignores the personal **hand** calibration.
Hand mode still accepts any pose and keeps its existing calibrated mapping.

This is camera-plane position following, with fixed drone depth. It does not
estimate your distance from a real drone. Both targets use the existing bounded
simulation workspace, speed/acceleration limits and landing route.

## Local model and validation

`models/pose_landmarker_lite.task` is the versioned MediaPipe Lite pose model.
Its source URL, byte count and SHA256 are recorded in the adjacent JSON file.
It loads before a Body takeoff request is sent. If loading fails, the Follow
choice stays grounded and Hand remains available. Camera frames are processed
locally and are not recorded or uploaded by this feature.

Checks cover torso confidence, missing/multiple people, mirrored mapping,
local Follow selection, ground locks, absence of tracking targets during loss,
the actual sender loop, and native tracking/hover/landing. The model was loaded
and checked on an empty image. Recognition with your own camera, lighting,
clothing and posture still needs a visual acceptance pass.

Restart the simulator and webcam after landing to load the new body-selection
packet and interface. No WSL shutdown or dependency installation is needed.
