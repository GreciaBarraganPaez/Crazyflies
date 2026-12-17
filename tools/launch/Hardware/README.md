# Hardware launchers

These launchers are started by double-clicking them from Windows. They all run
from the project root and keep the window open so connection messages remain
visible.

## Full startup

Double-click `Start-Hardware-SwarmGesture.cmd`. It first checks the integrated
Flow Deck. External powered decks/boards are not part of this workflow. If the check passes, it starts the ROS hub with RViz and the webcam,
as well as a **SwarmGesture - Physical Crazyflie** window. This window hosts
the WSL link and Crazyradio bridge.

1. `Test-Hardware-Connection.cmd` checks supervisor telemetry without sending
   commands to the drone.
2. `Start-Hardware-Bridge.cmd` connects the Crazyflie to an already running ROS
   hub.
3. `Start-Hardware-Telemetry.cmd` sends battery and attitude data to the ROS
   receiver. Run it with the Crazyradio bridge closed.
4. `Land-Hardware.cmd` and `Emergency-Stop-Hardware.cmd` send local commands to
   the bridge. Use Ctrl+C in the window for a normal shutdown.

Configure the URI in `$Uri` in `Start-Hardware.ps1`. The virtual reference is
`cf231`. The takeoff gesture in the simulation activates physical tracking.
See the [flow and logs](../../../Hardware_Implementation/ROS_HARDWARE_BRIDGE.md).
