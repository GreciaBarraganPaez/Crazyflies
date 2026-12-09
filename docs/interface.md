# One-window interface

Start with `Start-SwarmGesture.cmd`. The unified hub now uses one resizable window.

## Main

The camera is on the left and a live drone preview is on the right. The preview
uses actual simulator positions, not an animation predicted from your gesture.
Use the Front/3D button (V) to change the viewpoint. RViz remains available as
an independent simulation inspection tool; it is not embedded or screen-captured.

Click **Start gestures** (E), then hold 1/2/3 fingers to choose Formations, Snake
or Follow. Follow first asks for **1 Hand / 2 Body / 3 3D demo** before takeoff.
The cards describe gestures; clicking a mode card does not fly.
The screen shows the next step, detected gesture and real hold progress.
Two fists, held 1.2 seconds, ends the run, lands and returns to the menu.

Only the most useful reminders appear on Main. The controls remain the same.

## Help

Use **Help / H** for the start walkthrough and the gesture map for the current
mode. Navigation is local and never selects a flight mode or sends a command.
Gesture recognition stays active while reading. Pause gestures with E if desired;
existing motion can continue. **End run / X** still requests landing while paused.

From the grounded menu, **Practice gestures / P** opens a camera-only exercise.
Choose Menu, Formations or Snake to see recognition and real hold progress.
No gesture or tracking commands are sent. E cannot enable sending during Practice.
P exits; sending remains off until you explicitly enable it. Practice closes if
status is lost or another controller changes the simulator out of the ground menu.

## Details

Use **Details / D** for connection/flight information, the last gesture and optional
Follow camera-range calibration. The camera remains visible during calibration.
From the grounded menu, C starts calibration; Space captures each edge, C cancels,
and R resets the range. Sending stays off until you enable it again.

Use **Main / M** to return. Closing the window or pressing Q follows the existing
quit path, which requests landing but does not wait for ground confirmation.

## Implementation and validation

`app/hub_dashboard.py` owns presentation and local navigation. `app/drone_view.py`
projects the measured scene into a front or angled view and shares the existing
formation color logic. The simulator adds a read-only `scene` snapshot to UDP
status replies. It contains nineteen positions and optional Snake roles/head.
The ROS marker-status topic stays unchanged and small.

Missing/stale status clears the drone preview rather than displaying old positions
as live. An older server that lacks snapshots displays a waiting message; restart
both the simulator and webcam to load this update. No WSL shutdown is required.
The flight planner is unchanged. Follow now adds the grounded Hand/Body choice.

Standalone tools and Gesture Lab keep their layouts. `--camera-overlay` remains
available when launching `app.gesture_sender` directly to use the previous overlay.

If the Windows camera opens without frames at startup, the webcam tries a brief
warmup and then DirectShow. It does not replace a running camera after tracking
loss; existing loss/quit behavior is retained.

## Smoother live preview

The webcam requests hub status at up to 30 Hz rather than 10 Hz, and consumes
new replies again after camera inference, just before drawing. The simulator
adds a monotonic sample number, simulation time and measured velocity to scene
snapshots. Older reordered samples are ignored.

Display-only prediction advances positions from measured velocities for at most
50 ms between snapshots, scaled to observed simulation time. It does not update
any controller or overwrite the measured hub status. If the scene stops updating
for 250 ms the preview clears instead of inventing continued movement. Older
servers without velocity/sample fields still draw measured positions normally.
Actual frame rate also depends on camera inference and the computer's load.

The camera also requests a one-frame capture buffer where its backend supports
that setting; unsupported backends are allowed to keep their default.
