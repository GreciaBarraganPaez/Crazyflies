# Unified gesture hub

`Start-SwarmGesture.cmd` is the entry point. It opens the existing four terminals
once: shared simulator/controller/RViz, status console, mode-aware colors and webcam.
Mode changes do not restart ROS or the camera. This hub supports ideal preview
only; standalone formations, automatic Snake, playable Snake and physics remain
available through `SwarmGesture-Tools.cmd`.

## Start and select

Stop the previous programs before starting this new server version. In the integrated
window, click **Start gestures** or press **E**. When the
ground menu is visible, hold one of these single-hand poses for 0.7 seconds:

| Menu pose | Mode | Active drones |
| --- | --- | --- |
| One index finger | Formations | 19 |
| Two fingers / peace | Playable Snake | 8 |
| Three fingers | Follow choice: 1 Hand / 2 Body / 3 3D demo | 1 (`cf231`) |

Hold the chosen menu pose for 0.7 seconds: selecting the mode starts takeoff
automatically for Formations/Snake. Follow first opens a grounded choice: hold
one finger for Hand, two for Body or three for the 3D RViz demo; that choice starts takeoff. There is no
separate arming pose, and hands can stay
visible. Snake starts its game after takeoff; Formations waits for a formation
pose, and Follow tracks one hand in any pose. Fresh measured ground confirmation
is still required before selecting a mode. Standalone tools retain their
manual arming and original palm controls.

## Global controls

| Gesture/input | Action |
| --- | --- |
| Two fists held 1.2 seconds | Return to the grid, land, then open the ground menu |
| Palm or single fist | No command |
| X in webcam | End run, land/menu and disable sending |
| E in webcam | Enable/disable sending |

The ground menu remains locked until the active controller finishes landing and
fresh authoritative simulator positions confirm all 19 drones at their assigned ground points.
Unused drones remain grounded. Selection packets during flight or landing are
ignored. A pose held through a mode change cannot become a flight command: the
sender waits for the selecting pose to change before accepting the next command.
The new pose must last at least 0.2 seconds, so a one-frame tracking flicker does
not release a held selection. Normal command hold timing still applies.
Removing hands is optional. Two-fist requests remain available during
this barrier. Two index fingers remain a reserved non-formation pose, with no
arming event emitted by the hub sender.

## Commands inside each mode

**Formations:** existing single-hand and custom trained two-hand formation
gestures are preserved. Peace = heart, three = sine, OK = spiral; the recorded
moon pose is usable when included in the chosen single-hand classifier. Without
a custom pair model, two peace signs = moon and two OK signs = helix. The global
two-fist/two-index rules take priority over the custom pair classifier.

**Snake:** selecting it starts takeoff and then the game automatically. Point your index finger or thumb
in the desired left/right/up/down direction, keeping the other fingers folded. Hold for
0.1 seconds with at least two valid observations; hand position in the image does not steer. Diagonal/unclear pointing
keeps the previous heading. Directions are relative to the mirrored camera.
During ordinary motion, a certified partial-cell replan can apply a new turn at
the approaching cell instead of one full cell later. It preserves position,
velocity and acceleration. Very late requests, unsafe turns and active apple
launches retain their committed path; the requested direction is used for the
next available certified segment. All five apples remain available;
an eaten drone becomes the head. Completion or a blocked route returns to the
airborne grid. Two fists then lands and returns to the mode menu. The eight game
drones retain their original hub grid assignments for landing; the other eleven
stay on the ground.

A single fist is ignored in Snake and keeps the previous heading. This prevents
an older classifier's rotated-pointer mistake from stopping play. The sender
checks a straight index and folded other fingers before applying the old
per-hand label; the game controller also ignores single-fist packets. Two fists
ends the run and lands/menu; palm has no command in the hub. The standalone game's
keyboard `grid` command remains available.

Thumb pointing steers only. Follow tracks any hand pose, independently of gesture recognition. The camera identifies whether it
is using index or thumb geometry. Ambiguous/diagonal poses keep the last heading.

**Follow:** after takeoff, move one hand in any pose. Gesture labels are ignored.
With two hands visible, tracking pauses; two fists still ends the run. The mirrored
camera's left/right position controls world X and up/down controls height. Depth
is fixed at Y=-1.3 m. Targets are limited to X=-3.5..3.5 m and Z=1.8..4.8 m;
native paths are checked against a wider bounded workspace. Motion has limited
speed, acceleration and jerk, and joins in position, velocity and acceleration.
The cruise command is 0.85 m/s per axis; full polynomial velocity bounds must
remain below 1.2 m/s per axis. Segments overlap so the native planner keeps
moving between updates rather than stopping at every short endpoint.
If valid hand updates stop for 0.6 seconds, the drone decelerates into a hover.
Hand mode follows hand position; Body mode follows the visible torso. Both use
a bounded camera plane with fixed drone depth rather than depth estimation.
[Body following](body-follow.md) now uses the same bounded follow interface.

Follow now supports optional [camera-range calibration](hand-follow.md) with
**C** while grounded and unarmed; **Space** captures each comfortable edge.
Camera and RViz feedback distinguish tracking, slowing after hand loss and
hovering. The flight workspace and motion limits remain unchanged.

## Files and extension points

| Component | Responsibility |
| --- | --- |
| `app/hub_input.py` | Mode-dependent gesture meanings, longer global holds, release barrier |
| `app/hub_link.py` | Fresh status, acknowledged/retried commands, tracking stream |
| `simulation/core/hub_protocol.py` | Bounded, versioned UDP packets |
| `simulation/controllers/hub_controller.py` | Ground-verified mode ownership and child-controller routing |
| `simulation/core/fleet_subset.py` | Scope takeoff/landing to the active drones |
| `simulation/core/preview_client.py` | High-level adapters to this process's simulator callbacks; no external fleet or firmware discovery |
| `simulation/servers/hub_server.py` | Shared 19-drone ideal-motion server |
| `simulation/runtime/hub_app.py` | Hosts the flight controllers and acknowledged UDP endpoint inside the server |
| `simulation/tools/hub_console.py` | Terminal 2 status and keyboard fallback; does not start a second controller |
| `simulation/scenes/hub_snake.py`, `simulation/runtime/hub_snake.py` | Existing game adapted to original home assignments |
| `simulation/controllers/hand_follow_controller.py` | One-drone lifecycle and follow commands |
| `simulation/core/follow_motion.py`, `simulation/runtime/hand_follow.py` | Bounded continuous follow trajectories and loss handling |
| `simulation/visualization/hub_markers.py`, `simulation/config/hub.rviz` | Mode colors, board, legend and shared saved view |

The hub's marker publisher retains a complete snapshot from its first publish
and refreshes with a steady-clock timer, so RViz reconnects do not depend on
the simulation clock's startup timing.

Hub packets include a server session, mode epoch and command sequence. Retries
execute once, and old-session/old-mode commands are rejected. The camera stops
sending new commands when status is stale. This adds delivery feedback to the
hub; legacy standalone modes retain the original ASCII protocol. It is not an
authenticated network protocol or a physical-flight safety system.

The Windows sender verifies a status handshake against loopback and the current
WSL addresses before opening the camera. On this machine's mirrored WSL network,
`127.0.0.1` is the verified route; blindly choosing the first LAN address fails.

From the project root, use the regular offline suite. The native integration
check uses its own simulator on **ROS domain 90**:

```bash
ROS_DOMAIN_ID=90 python3 -m simulation.checks.check_hub
ROS_DOMAIN_ID=91 python3 -m simulation.checks.check_hub_transport
```

The native check covers formations, transitions, eight-drone Snake, one-drone hand following,
tracking loss and verified landing between modes. Planned/measured ideal point
separation does not validate real rotor clearance or physical tracking errors.
The separate transport check starts and stops its own real launch, bridge and
markers, then exercises UDP selection, takeoff without arming, tracking and measured
landing on domain 91. It does not use the live project's domain.

Land before stopping terminal 1. Terminal 2 is a status console; restarting it
does not reload flight-controller code. Controller/motion edits in hub mode
require a full project restart after landing. Standalone modes keep their
previous bridge restart procedures.
