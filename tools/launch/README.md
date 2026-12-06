# Launcher internals and optional shortcuts

Use `Start-SwarmGesture.cmd` in the project root for the unified gesture hub, or
`SwarmGesture-Tools.cmd` for the optional mode/restart/recovery menu.

The small CMD files here are convenience aliases for
`Start-SwarmGesture.ps1`. They are kept for direct access, but you do not need
them for normal startup. They resolve the project root before running.

The shared launcher uses the dedicated `SwarmGesture-Ubuntu` WSL distribution.
It prefers `.venv/Scripts/python.exe` when camera/ML dependencies import there,
otherwise it uses the installed `python` command with those dependencies. The
start output prints the selected Python path; Webcam and Gesture Lab use the
same resolver. No environment is recreated or upgraded during startup.

See [the file guide](../../docs/project-map.md) for each shortcut's purpose and
[launching instructions](../../docs/launching.md) for detailed controls.

The hub keeps the four terminals open across mode switches. See
[hub controls](../../docs/hub.md) for the ground-menu, takeoff and landing gestures.
Tools option 7 retains the previous standalone formation startup.
Option 8 opens the [gesture lab](../../docs/gesture-lab.md), with guided recording
and separate candidate evaluation/activation.
