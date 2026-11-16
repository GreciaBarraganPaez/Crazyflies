# Crazyflie hardware checks

These tools are read-only diagnostics. They do not arm, start motors, take
off, or send flight commands.

## Connection check

With `cfclient` closed and the Crazyflie powered on:

```powershell
python hardware/test_connection.py
```

## Telemetry check

```powershell
python hardware/test_telemetry.py
```

The telemetry check reads battery voltage and roll/pitch/yaw for ten seconds.

The Windows launcher in `tools/launch/Start-SwarmGesture.ps1` remains
simulation-only and is intentionally not connected to this hardware monitor.
