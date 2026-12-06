# Gesture control

The root launcher now runs the [unified gesture hub](hub.md). **Two fists**
held for 1.2 seconds lands and returns to its ground menu; there, **one / peace /
three** start formations / playable Snake / hand following, including takeoff.
No additional arming/takeoff pose or hands-out-of-camera step is required. Palm
and single fist do nothing in the hub. The controls below describe
formation input; standalone modes retain their previous mappings, including
two fists = airborne grid in the standalone two-hand formation sender.

See the agreed [gesture map and acceptance steps](gesture-map.md). Existing
one-hand shortcuts remain while custom poses are added gradually. Gesture Lab
option 6 previews current controls without training or sending commands.

To teach a custom two-hand pose, use [Gesture lab](gesture-lab.md), available
from Tools option 8. Its offline hub preview applies the same global gesture
priorities. Adding Heart alone preserves the untrained built-in Moon/Helix pairs.

Windows webcam -> MediaPipe 21 hand landmarks -> shared 63-feature normalization
-> mirrored SVM -> stable-gesture gate -> UDP 5055. In WSL: receiver -> controller
-> Crazyswarm2 simulator -> TF -> frame-locked RViz spheres.

| Label | Current default action |
| --- | --- |
| `one` | Start Formations from the hub menu; standalone takeoff after arming |
| `peace` | Continuous heart pulse |
| `three` | Continuous travelling sine wave |
| `ok` | Continuous spiral: constant-size back-and-forth rotation (8 seconds) |
| `fist` | No hub command; standalone grid return |
| `palm` | No hub command; standalone grid return/landing |
| `moon` | Moon phases after training a distinct single-hand Moon pose |

In the bridge terminal: **a + Enter** arms one takeoff; **x + Enter** requests
grid-first landing; **q + Enter** exits through the landing sequence.
Continuous-preview keyboard commands: `speed 0.5..1.25` while grounded
(for example `speed 1.25`), then arm again; `demo` after manual takeoff;
`demo off` to keep the current motion; `status` for current settings.
Speed resets to 1x on bridge restart. Any gesture or landing request cancels demo.

In the webcam window: **E** toggles transmission, **X** requests landing and
disables transmission, **Q** quits with a best-effort landing message.

The sender defaults to confidence >=0.80, a 0.7-second hold and 1.5-second
cooldown. A held label triggers once until changed/released. Unknown/uncertain
input sends nothing. UDP transmission is not a delivery acknowledgement.

## Two-hand formation commands

Standalone animation-preview startup enables `--two-hands` in the webcam sender.
The unified hub enables two-hand tracking through `--hub` and reserves its global
two-fist/two-index combinations before applying formation recognition.
With a trained `models/gesture_svm_two_hands.joblib`, the sender recognizes
formations from both hand shapes and their relative position. Train it using
the [gesture development tools](../tools/gestures/README.md#train-a-two-hand-formation-gesture).
The joint classifier handles two-hand formations once installed. Palm and
double-fist controls keep priority, and a single visible hand uses the existing
pose classifier. Without a joint model, the built-in pairs below apply.

| Visible poses | Command |
| --- | --- |
| One hand | Single-hand controls above |
| Two peace signs | Moon phases |
| Two OK signs | Moving 3D helix |
| Two fists | Return to airborne grid |
| A palm with any second pose | Grid return and landing |
| Other pairs, including uncertain recognition | No command |

Hold both poses for the normal 0.7 seconds. The joint classifier sees the
positions of the hands from left to right in the camera image. Both hands must
remain visible: losing one hand returns to single-hand recognition, with a new
hold required for a different command. The camera overlay displays each hand's
pose and the combined command. Verify the combined command in preview before
using it in the simulation.

For a camera-only check with no network sending, run from the project root:

```powershell
python -m app.gesture_sender --two-hands
```

Snake, physics and legacy modes keep their single-hand sender. Manual arming,
E to enable sending, and X to request landing remain unchanged. Swipes and other
time-dependent gestures are a later extension.

After landing, restart the bridge with `tools/launch/Restart-SwarmGesture-Bridge.cmd` only
once the old process has stopped. Startup/profile changes require restarting
ROS too; see [launcher instructions](launching.md).

For a UDP-only diagnostic, stop the real bridge, run
`python3 -m simulation.controllers.gesture_bridge --dry-run` from the project root in WSL, then use
`python -m simulation.tools.send_test_gesture --host WSL_IP --gesture peace` from the
Windows project root. Stop the dry-run before starting the real bridge.

All flight work remains simulation-only. Palm/X request controlled landing,
not a guaranteed emergency motor cutoff. Planned/ideal-preview separation
checks do not validate physical flight.


Moon phases: after manual takeoff, enter `moon` + Enter in the preview bridge.
The outline changes smoothly between full and half moon over a 10-second cycle
at 1x. It is also included in `demo`. `heart`, `sine` and `spiral` also work
as keyboard formation commands. This update requires a full restart after landing:
stop bridge, markers and webcam, then ROS last; run Start-SwarmGesture.cmd again.
