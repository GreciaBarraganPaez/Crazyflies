# Hand following and calibration

Use the normal `Start-SwarmGesture.cmd` launcher. On the grounded menu, three
fingers open Follow, then one finger selects Hand and starts takeoff. One drone follows one hand in any pose in the camera plane;
the other eighteen remain grounded. This is hand following, not body tracking.

No physical drone is required. Choosing Hand in the Follow submenu starts takeoff automatically.
Wait for the airborne grid, then move one hand in any pose. No additional arming
or takeoff pose is needed; the camera shows the current step.
Tracking uses the palm landmarks directly, independent of gesture labels and
classifier confidence. Open palm, fist and rotated poses all follow. With two
hands visible, tracking pauses rather than switching between hands.
Two fists ends the run and returns to the menu. Palm and single fist have no command.

## Set a comfortable camera range

Calibration is optional. The default uses the full camera frame. At the
**grounded menu**, before selecting Follow, click the webcam and press **C**. Sending
is disabled during calibration, and enabling it with E waits until calibration
finishes or is cancelled.

1. Move one hand in any pose to your comfortable **left** limit. Press **Space** and
   hold steady for about a second.
2. Repeat at your **right** limit, then your **top** and **bottom** limits.
3. Each edge needs a separate Space press. Keep only one hand visible.
   Tracking loss or movement restarts that edge's steady hold; too small a range
   asks for a retry.
4. After saving, press **E** to enable sending, then show three fingers and choose one finger for Hand.

C cancels an unfinished calibration and retains the previous bounds. **R** resets
to the full camera frame at the grounded menu. If mode/status changes while
calibrating, calibration is cancelled and sending remains disabled.

The rectangle is drawn on the mirrored Follow camera image. Inside it, the palm
position maps to the existing X=-3.5..3.5 m and Z=1.8..4.8 m target range. Outside
it, valid camera positions clamp to the nearest target edge. Depth remains fixed
at Y=-1.3 m. Calibration changes camera sensitivity, not flight speed or the
workspace limits checked by the motion planner. Snake steering is unchanged.

Personal bounds are saved to `data/calibration/follow-camera.json`, ignored by
Git. Moving the camera or changing your sitting/standing position may require
recalibration. Invalid settings produce a startup message and use full-frame
bounds without overwriting the file.

## Tracking feedback

| State | Meaning | Active drone color in RViz |
| --- | --- | --- |
| TRACKING | Fresh hand-position targets are arriving | Green |
| HAND LOST | Input is more than 0.6 seconds old; the drone is slowing | Orange |
| HOVER | The stale-input motion has slowed below the feedback threshold | Blue |
| READY | Follow control is inactive; select Follow to take off | Gold |

The camera and RViz caption use the same simulator feedback. Showing one hand again
resumes following after tracking loss. Stale hub status stops new camera
commands; the existing runtime loss handling brakes the drone. Hover feedback
uses the native trajectory's speed, not a physical sensor measurement.

Two fists ends the run, lands and opens the mode menu. Palm and single fist
are ignored; tracking loss still brakes to hover. This remains an ideal
simulation feature.

## Restart and check

This update changes both the webcam and server, so land, stop the existing
programs, and restart through the normal launcher. Restarting only terminal 2
does not reload the embedded controller.

Check calibrated left/right/up/down motion, remove your hand until the caption
shows HOVER, then show your hand again. Verify open palm and single fist continue following, then end with two fists and wait for the ground menu.
Automated checks cover mapping bounds, deliberate capture, settings validation,
native tracking loss/resume and the retained RViz hover caption/color. Visual
acceptance on the user's actual camera remains necessary.
