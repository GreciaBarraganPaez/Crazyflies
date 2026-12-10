# ROS 2 → Physical Crazyflie

The ROS 2 hub publishes flight state, while TF provides the movement of
`cf231`. The adapter calculates velocities from TF and forwards samples to the
Crazyradio bridge through the WSL process output. The physical Crazyflie
receives flight and velocity commands. The normal simulation keeps its own
launcher.

## Safe startup

Open `Start-Hardware-SwarmGesture.cmd` from Windows. The pre-flight test must
receive telemetry from the configured Crazyflie before ROS, RViz, and the
webcam are started. In the **SwarmGesture - Physical Crazyflie** window, wait
for the message `cf231 state received from WSL`.

In Formations, the one-finger gesture triggers takeoff after the simulation is
armed. The bridge waits for a new `grounded` to `taking_off` transition and
checks the supervisor and estimated altitude before requesting takeoff. Once
the physical drone confirms flight, the bridge sends the velocities for
`cf231`. A virtual landing command or loss of recent samples requests landing
while the radio remains connected.

Logs are written to `Hardware_Implementation/logs/radio_bridge_*.jsonl`.
`virtual_link_ready` confirms ROS reception, `takeoff_sent` records the
firmware request, and `following` appears with the first velocity command.
`takeoff_rejected` and `takeoff_unconfirmed` include the observed state.
