# Read-only Crazyflie telemetry in ROS 2

This is the first hybrid integration step. A Windows process reads battery
voltage and attitude from one explicitly selected Crazyflie and sends those
values to a ROS 2 receiver in WSL. It does **not** arm, take off, send setpoints,
or provide world-frame XYZ position. The normal ROS preview remains simulation
only; this does not yet replace a simulated fleet member with hardware.

## Start the ROS receiver

In WSL, from the project root:

```bash
source /opt/ros/jazzy/setup.bash
python3 -m simulation.servers.hardware_telemetry_server \
  --ros-args -p selected_drone:=cf240
```

Replace `cf240` with the fleet identity to associate with the physical drone.
The node listens on UDP port `5056` and publishes
`/swarmgesture/hardware/telemetry`.

## Find and monitor one Crazyflie

In a Windows PowerShell terminal using the project's Python environment, scan
for visible radios:

```powershell
python -m hardware.telemetry_sender --scan
```

Use the exact URI shown by the scan and the WSL IPv4 address from `hostname -I`
to start the read-only sender:

```powershell
python -m hardware.telemetry_sender --uri "radio://..." `
  --drone-name cf240 --host <WSL_IP>
```

Use the same fleet name in both commands. In WSL, inspect the messages with:

```bash
ros2 topic echo /swarmgesture/hardware/telemetry
```

Stop the sender with Ctrl+C. The receiver filters packets by the selected name,
validates their fields, and rejects stale telemetry.

## Flight limitation

Attitude and battery are not position. The manual hover test's thrust and
attitude inputs do not provide a mapping from a requested XYZ coordinate to a
safe, closed-loop flight command. Do not connect this telemetry-only path to
the simulator's movement commands. Autonomous movement requires a suitable
localization source, a hardware control backend, and separate physical-flight
validation.
