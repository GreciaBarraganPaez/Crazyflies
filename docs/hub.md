# Unified gesture hub

`Start-SwarmGesture.cmd` is the entry point. It opens the existing four terminals
once: shared simulator/controller/RViz, status console, mode-aware colors and webcam.
Mode changes do not restart ROS or the camera. This hub supports ideal preview
only; standalone formations, automatic Snake, playable Snake and physics remain
available through `SwarmGesture-Tools.cmd`.

## Start and select

Stop the previous programs before starting this new server version. In the webcam
window, press **E** to enable commands, then remove your hands briefly. When the
ground menu is visible, hold one of these single-hand poses for 0.7 seconds:

| Menu pose | Mode | Active drones |
| --- | --- | --- |
| One index finger | Formations | 19 |
| Two fingers / peace | Playable Snake | 8 |
| Three fingers | Hand following | 1 (`cf231`) |

Selecting a mode does not arm or launch drones. Remove your hands briefly after
selection, hold **two index fingers (one on each hand)** for 1 second to arm,
then show **one index finger** to take off. Arming from the bridge with `a` also
remains available. Each takeoff needs a new arming action.

## Global controls

| Gesture/input | Action |
| --- | --- |
| Two fists held 1.2 seconds | Return to the grid, land, then open the ground menu |
| Palm | Grid return and landing; remain in the selected mode |
| One fist | Airborne grid return; remain in the selected mode |
| Two index fingers held 1 second | Arm a grounded selected mode |
| X in webcam | Request landing and disable sending |
| E in webcam | Enable/disable sending |

The ground menu remains locked until the active controller finishes landing and
fresh authoritative simulator positions confirm all 19 drones at their assigned ground points.
Unused drones remain grounded. Selection packets during flight or landing are
ignored. A pose held through a mode change cannot become a flight command: the
sender requires at least 0.35 seconds of neutral/absent input before accepting
the new context. Palm and two-fist requests remain available during this barrier.

## Commands inside each mode

**Formations:** existing single-hand and custom trained two-hand formation
gestures are preserved. Peace = heart, three = sine, OK = spiral; the recorded
moon pose is usable when included in the chosen single-hand classifier. Without
a custom pair model, two peace signs = moon and two OK signs = helix. The global
two-fist/two-index rules take priority over the custom pair classifier.

**Snake:** after takeoff, peace starts the game. Point one index finger and move
your hand left/right/up/down to steer early. All five apples remain available;
an eaten drone becomes the head. Completion or a blocked route returns to the
airborne grid. Two fists then lands and returns to the mode menu. The eight game
drones retain their original hub grid assignments for landing; the other eleven
stay on the ground.

**Follow:** after takeoff, point one index finger and move your hand. The mirrored
camera's left/right position controls world X and up/down controls height. Depth
is fixed at Y=-1.3 m. Targets are limited to X=-3.5..3.5 m and Z=1.8..4.8 m;
native paths are checked against a wider bounded workspace. Motion has limited
speed, acceleration and jerk, and joins in position, velocity and acceleration.
The cruise command is 0.85 m/s per axis; full polynomial velocity bounds must
remain below 1.2 m/s per axis. Segments overlap so the native planner keeps
moving between updates rather than stopping at every short endpoint.
If valid hand updates stop for 0.6 seconds, the drone decelerates into a hover.
This is hand-position following, not a body tracker or depth estimation.
Body following remains future work behind the same follow-mode interface.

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
markers, then exercises UDP selection, arming, takeoff, tracking and measured
landing on domain 91. It does not use the live project's domain.

Land before stopping terminal 1. Terminal 2 is a status console; restarting it
does not reload flight-controller code. Controller/motion edits in hub mode
require a full project restart after landing. Standalone modes keep their
previous bridge restart procedures.
