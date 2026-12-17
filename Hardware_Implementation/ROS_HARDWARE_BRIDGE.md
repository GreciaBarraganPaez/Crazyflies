# ROS 2 → Physical Crazyflie

The ROS 2 hub publishes flight state, while TF provides the movement of
`cf231`. The adapter calculates velocities from TF and forwards samples to the
Crazyradio bridge through the WSL process output. The physical Crazyflie
receives flight and velocity commands. This path assumes only the integrated
Flow Deck; external powered boards are not used. The normal simulation keeps
its own launcher.

## Safe startup

Open `Start-Hardware-SwarmGesture.cmd` from Windows. The pre-flight test must
receive Flow Deck range and optical-flow telemetry from the configured
Crazyflie before ROS, RViz, and the webcam are started. The bridge also refuses
takeoff if those Flow Deck variables are not present. It also stops at
connection when the firmware reports `system.selftestPassed = 0`: the
self-test failed at boot (usually a deck with bad pin contact), so the
stabilizer never starts and every telemetry value reads zero. If a Loco deck
is mounted, the bridge sets `loco.fwdToEstimator = 0` (event
`loco_deck_isolated`) so UWB ranges from any nearby anchors never mix with the
Flow Deck position. In the **SwarmGesture - Physical Crazyflie** window, wait
for the message `cf231 state received from WSL`.

In Formations, the one-finger gesture triggers takeoff after the simulation is
armed. The bridge waits for a new `grounded` to `taking_off` transition and
checks the supervisor, estimated altitude and
that the optical-flow sensor reports motion (all-zero deltas for 1.5 s mean it
is blind). It then resets the Kalman estimator (`kalman.resetEstimation`) on
the ground and waits up to 3 s for it to converge (stable position and
`kalman.varPX/PY/PZ` spread below 0.001) before requesting takeoff, so every
flight starts from a fresh estimate. This adds about one second before the
motors start. Once
the physical drone confirms flight, the bridge sends the velocities for
`cf231`. A virtual landing command or loss of recent samples requests landing
while the radio remains connected.

Logs are written to `Hardware_Implementation/logs/radio_bridge_*.jsonl`.
`virtual_link_ready` confirms ROS reception, `takeoff_sent` records the
firmware request, and `following` appears with the first velocity command.
`takeoff_rejected` and `takeoff_unconfirmed` include the observed state;
`takeoff_rejected` lists the failed checks in `problems`. `estimator_reset`
marks the start of the pre-flight reset and `takeoff_cancelled` a virtual
landing that arrived before the motors started.

While taking off, following or landing, the bridge cuts the motors
(`emergency_auto`) instead of landing when the position estimate jumps more
than 0.5 m between samples or the thrust stays at or above 60000 for 1 s
without climbing 5 cm, or roll/pitch exceed 25 degrees (the drone cannot hold
itself level). Takeoff is also rejected when the ground tilt exceeds 5
degrees (`superficie_no_nivelada`). Landing would keep flying on the same broken estimate.
After `emergency_auto`, restart the Crazyflie and the bridge.

WSL samples are checked for freshness by their arrival time on Windows and by
their extra delay relative to the last 2 s, never by comparing the WSL and
Windows wall clocks directly: the WSL clock drifts in a ~0.6 s sawtooth, and an
absolute check used to drop seconds of samples (including the takeoff
transition) without any log entry. Dropped samples now appear as
`virtual_sample_rejected`.
`coordinate_sample` records the virtual ROS position/velocity together with
the physical Flow Deck position, relative takeoff origin, height range and
optical-flow deltas for later calibration.

## Scaled mode (`--scale`)

`python -m Hardware_Implementation.radio_bridge ... --scale 0.25` (or
`Start-Hardware.ps1 -Scale 0.25`) makes the real drone fly the virtual drone's path
shrunk by that factor, as absolute position targets, instead of copying its
velocity. The target is anchored where following starts and is hard-clamped to a
1.5 x 1.5 m box centred on the takeoff point (0.10 m margin), to 0.23-0.75 m of
height, and moves at most 0.20 m/s. With `speed 0.5` in the simulation and
`--scale 0.1`, every figure stays under 0.2 m/s real speed. Without `--scale` the
bridge keeps the velocity-following behaviour.
