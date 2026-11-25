# Crazyflie hardware checks

These are separate hardware tools. The normal SwarmGesture launcher runs only
the simulation hub and does not invoke them.

| Script | Actual effect |
| --- | --- |
| `test_connection.py` | Radio connection diagnostic |
| `test_telemetry.py` | Reads battery and attitude telemetry |
| `test_motors_no_props.py` | Actuates individual motors; requires its explicit no-propeller confirmation |
| `test_hover.py` | Manual keyboard thrust/flight commands; does not provide position or height hold |

Optional dependencies: `python -m pip install -r hardware/requirements.txt`.
Generated logs and radio caches stay local. These scripts are not part of the
offline simulation test suite. The motor/flight scripts must be run deliberately;
they were not executed during repository integration.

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
