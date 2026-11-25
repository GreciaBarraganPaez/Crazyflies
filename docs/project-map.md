# Where things live

The main folder is for starting the project and finding its documentation.
Implementation files and optional utilities are grouped by purpose.

## Main folder

| File/folder | What it does | Needed for everyday use? |
| --- | --- | --- |
| `Start-SwarmGesture.cmd` | Starts the shared formation/Snake/follow gesture hub | Yes |
| `SwarmGesture-Tools.cmd` | Menu for games, physics, bridge restarts and WSL recovery | Optional |
| `README.md` | Starting instructions and folder overview | Reference |
| `requirements.txt` | Windows Python dependencies | Setup/maintenance |
| `pytest.ini` | Test discovery settings | Development |
| `.gitignore`, `.gitattributes` | Version-control exclusions and Bash line endings | Keep |
| `.venv/` | Existing local Python environment | Keep; do not move |
| `app/`, `simulation/` | Working Windows input app and ROS simulation | Yes |
| `tools/`, `docs/` | Optional utilities and documentation | Keep |
| `models/`, `data/`, `reports/`, `archive/` | Assets, data and project evidence | Keep |

Python creates `__pycache__/` folders inside code folders. They are generated
cache files, ignored by Git, and contain no source code or training samples.

## Why there were seven CMD files

Only the main start shortcut is necessary. The others were small convenience
wrappers around one shared PowerShell launcher; they were not seven independent
implementations. They now live together in `tools/launch/`, and the tools menu
provides their actions without requiring you to find the correct file.

| Optional shortcut in `tools/launch/` | Purpose |
| --- | --- |
| `Start-SwarmGesture-Snake.cmd` | Automatic nineteen-drone Snake animation |
| `Start-SwarmGesture-Snake-Player.cmd` | Eight-drone hand-controlled game |
| `Start-SwarmGesture-Physics.cmd` | Slower physics profile |
| `Restart-SwarmGesture-Bridge.cmd` | Restart the stopped formation bridge after landing |
| `Restart-SwarmGesture-Snake-Bridge.cmd` | Restart the stopped automatic Snake bridge |
| `Start-SwarmGesture-Clean.cmd` | Confirmed WSL shutdown and recovery; not routine startup |

`tools/launch/Start-SwarmGesture.ps1` is the shared implementation. It finds the
project root, checks required files/WSLg, opens the four terminals and selects
the requested mode. The tools menu can restart the hand-game bridge too.

In the hub, two fists lands and opens mode selection without restarting programs.
Land and stop the existing programs before changing standalone launch profiles. WSL recovery retains
its confirmation because it stops every WSL application, including Docker.

## What the Python modules do

| New location | Purpose | Used by |
| --- | --- | --- |
| `app/gesture_sender.py` | Webcam, MediaPipe, classifier, display and UDP sender | Every launch |
| `app/gesture_features.py` | Converts 21 landmarks into the same normalized 63 features used in training | Sender, recorder, trainer, prediction preview |
| `app/gesture_gate.py` | Requires a stable gesture and suppresses repeated triggers | Sender |
| `app/hand_steering.py` | Hand-position zones and debounce | Hand-game sender mode |
| `app/hand_commands.py` | Existing pose combinations and single-hand command allowlist | Sender |
| `app/hub_input.py`, `app/hub_link.py` | Global gestures, release barrier and acknowledged commands | Unified hub |
| `tools/gestures/record_gestures.py` | Records labeled landmark CSV samples | Dataset collection |
| `tools/gestures/train_model.py` | Trains/evaluates the SVM and writes reports/models | Model development |
| `tools/gestures/predict_live.py` | Shows classifier predictions without sending drone commands | Recognition diagnostics |
| `tools/gestures/hand_tracker.py` | Original landmark-only webcam demo | Tracking diagnostics |
| `tools/gestures/gesture_lab.py` | Dataset readiness, candidate training, preview and reversible activation | Tools option 8 |
| `tools/gestures/capture_plan.py` | Guided capture timing, step progress and labels | Recorder and offline checks |

The last four tools are not needed to run formations. They remain useful for
the AI project's training and evaluation work, so they were moved, not deleted.
Feature extraction, filtering, steering logic and the trained models retain
their behavior.

For manual sender startup, run `python -m app.gesture_sender --help` from the
project root. Developer tools can be run directly, for example
`python tools/gestures/train_model.py --help`. Their default asset/data paths
resolve from the project location rather than the terminal's working directory.

The MediaPipe file moved from the main folder to
`models/hand_landmarker.task`. It is required by tracking/recognition. The
launcher and all four webcam/developer tools use its new location.

The simulation code is now grouped by responsibility too. See the
[simulation folder guide](../simulation/README.md) and its separate tests/checks
guides. Historical archives remain preserved.
