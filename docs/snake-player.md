# Hand-controlled Snake

Run **tools/launch/Start-SwarmGesture-Snake-Player.cmd** for the separate playable mode.
It uses **eight actual simulated drones**: three snake members and five visible
red apples. There is always one snake; it never splits. The board is a saved
10-by-8 grid with a static outline, so no drones are reserved as border markers.

The existing **tools/launch/Start-SwarmGesture-Snake.cmd** remains the nineteen-drone automatic
animation, including winding routes, two-snake splitting and automatic completion
return. Heart, sine, spiral and moon remain on **Start-SwarmGesture.cmd**.

## Starting and steering

Land and stop the four programs before switching modes. Start the new player
launcher and wait for Listening on UDP in the bridge terminal.

1. Enter `a` + Enter in the bridge terminal to arm.
2. Click the webcam window and press **E** to enable sending.
3. Show **one finger** to take off to the eight-drone airborne grid.
4. Show **peace** to start the game. Three or OK also starts it.
5. Point your **index finger or thumb** toward **LEFT**, **RIGHT**, **UP** or **DOWN** in
   the mirrored webcam view, with the other fingers folded. Moving the whole
   hand around the image does not steer. These are absolute board directions.

The pointing gesture needs about 0.1 s of stable direction; repeated packets
tolerate UDP loss. Diagonal/unclear pointing and tracking loss send no new turn.
The camera shows the direction recognized from the index-finger landmarks.
For thumb pointing, fold all four fingers and extend the thumb clearly away
from the fist. Thumb steering does not start takeoff; use the index for takeoff.
The snake continues its committed motion until a new valid turn or grid return.

No additional gesture recordings are required for the index/thumb pointing detector.
The previous position-zone steering remains available with the optional webcam
argument `--snake-steering position`. The launcher defaults to pointing gestures.
Verified pointing geometry takes precedence over an old one-hand model calling
the rotated index a fist. The small wrist captions show the raw **Model** label;
the main caption shows effective pointing from landmarks. Geometry tests cover
the full image-plane rotation circle; this does not assert tracking through
occlusion or fingers pointing directly toward the camera.

Each cell takes 2.4 s. During ordinary motion, a turn can replan the remaining
part of the current cell, targeting the approaching corner. The replacement
starts from the native position/velocity/acceleration and keeps those continuous,
with a complete spacing certificate and speed/acceleration bounds. It is installed
about 0.12 s after an accepted input; the pointing gesture itself has a 0.1 s hold.
The replanner needs at least 0.55 s remaining after that planning allowance.
Very late turns use the next available cell. Apple launches retain their smooth
pickup motion, but their next segment can still receive direction updates.
Immediate 180-degree reversals and turns into the body are
ignored. If the requested turn is blocked, the snake continues straight when
that is clear. If no clear forward path can be certified, the game returns to
the airborne grid instead of moving into a wall, body or apple.

**Single fist** keeps the current heading. In the hub, **two fists** deliberately
lands and returns to the mode menu. Keyboard `grid` requests an airborne grid
return. **Palm** or keyboard **X** requests the
verified grid-first landing sequence; X also disables webcam sending. **Q** quits
the webcam with the existing best-effort landing request. Keyboard `x` + Enter
in the bridge lands; `q` + Enter performs controlled shutdown.

## Apples and completion

The eaten apple drone accelerates ahead and becomes the new gold head when the
previous head reaches its original cell. Existing body drones stay teal and
follow the same rounded path without stopping. Apples remain red until the
handoff. There is no traveling color pulse.

Collect all five apples to reach eight snake members. The fleet then returns
automatically to its airborne grid. Show peace to restart, or palm to land.
After any landing, manual arming with `a` is required again.

## Implementation and validation

- `simulation/scenes/play_snake.py`: independent eight-drone layout, trail,
  future turns, apple/head identity and certified trajectories.
- `simulation/runtime/play_snake.py`: prepares future turns without replacing
  current motion; uses the shared finite native-trajectory scheduler.
- `app/hand_steering.py`: pure four-zone hand-position gate. The sender enables it
  only with `--snake-player`; the six trained gesture labels are unchanged.
- `simulation/controllers/play_snake_controller.py`, `simulation/servers/play_snake_server.py`, `simulation/visualization/play_snake_markers.py`:
  separate input, scene and view; topics under `/swarmgesture/snake_player/`.
- `config/snake-player.yaml` and `config/snake-player.rviz`: separate fleet and
  saved view. The default nineteen-drone YAML is preserved.

Run the offline suite from the project root:

```powershell
python -m unittest discover -s simulation/tests -t . -p "test_*.py" -q
```

From the project root in a configured WSL shell:

```bash
ROS_DOMAIN_ID=89 python3 -m simulation.checks.check_play_snake
ROS_DOMAIN_ID=89 python3 -m simulation.checks.check_play_snake_markers
```

The native game test uses scripted directional input through the same controller
entry point as webcam UDP. It checks all four directions, all five pickups,
growth, one snake only, actual eight-drone count, positive body speed, full
collection return/restart, blocked-path return, palm during growth and manual
rearming. The marker test checks a genuinely retained snapshot, eight TF-bound
drones, five apples and the actual new head label. Human hand recognition still
depends on camera visibility and the existing SVM confidence threshold.

This remains ideal simulation. Whole-fleet trajectories must certify >=0.52 m
center separation and altitude >0.6 m; those checks do not establish physical
rotor clearance or real tracking performance.

## Live grid and steering latency

The integrated panel now draws the same 10-by-8 grid and cell boundaries as the
playable game. Snake enters a front view automatically; the view button can
still switch to 3D. The rendered grid uses the scene's existing board constants.

Pointing needs a 0.1-second hold and at least two valid observations. An unclear
frame sends no turn; a gap of up to 80 ms can retain the current hold timer.
A changed direction starts a new hold, and disabling sending resets it immediately.
New valid turns replace older unacknowledged steering requests. They never replace
landing, mode changes or the global two-fist command.

The responsive-turn planning lead is 120 ms instead of 250 ms. Trajectory speed,
acceleration, clearance checks and the minimum remaining turn time are unchanged.
Very late, unsafe, reverse or apple-launch turns can still wait for the next safe
cell. This update changes input latency, not the game's 2.4-second cell duration.

The isolated native check recorded a 120 ms maximum turn-install delay, two
responsive turns, zero missed joins and retained fleet separation. This measures
accepted controller input to native path installation; camera exposure/inference,
gesture hold, transport and motion through the corner add their own time.
