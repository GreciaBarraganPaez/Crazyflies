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

The clock extension adds paired-hand recognition without replacing the original
one-hand pipeline:

| Location | Purpose |
| --- | --- |
| `app/two_hand_gesture.py` | Live rule-based detector for a closed wrist plus pointing index |
| `app/two_hand_features.py` | Normalizes two hands into 126 paired features |
| `simulation/formations/clock.py` | Analog clock geometry and local-time hands |
| `tools/gestures/train_two_hand_model.py` | Configurable two-hand SVM training and evaluation |
| `models/two_hand_model.joblib` | Configurable two-hand trained model |
| `reports/clock/` | Clock evaluation report and confusion matrix |
| `docs/clock.md` | Clock controls, data collection and limitations |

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
| `app/gesture_sender.py` | Webcam, MediaPipe, classifier and UDP sender | Every launch |
| `app/gesture_practice.py` | Grounded, local gesture exercises without drone commands | Help / Practice |
| `app/follow_selection.py` | Grounded Hand / Body submenu | Follow |
| `simulation/core/follow_demo.py` | Bounded metric person proxy and 3D offset target | 3D Follow demo |
| `simulation/visualization/follow_target.py` | RViz X/Y/Z destination handles and person proxy | 3D Follow demo |
| `app/camera_capture.py` | Bounded startup warmup and Windows camera backend fallback | Webcam |
| `app/body_tracking.py` | Confidence-checked torso target from local pose landmarks | Body follow |
| `app/drone_view.py` | Read-only view of actual simulator positions | Unified hub |
| `app/hub_dashboard.py` | One-window Main / Help / Details interface with camera preview | Unified hub |
| `app/gesture_features.py` | Converts 21 landmarks into the same normalized 63 features used in training | Sender, recorder, trainer, prediction preview |
| `app/gesture_gate.py` | Requires a stable gesture and suppresses repeated triggers | Sender |
| `app/hand_steering.py` | Hand-position zones and debounce | Hand-game sender mode |
| `app/hand_commands.py` | Existing pose combinations and single-hand command allowlist | Sender |
| `app/hub_input.py`, `app/hub_link.py` | Global gestures, release barrier and acknowledged commands | Unified hub |
| `app/follow_calibration.py` | Comfortable camera range, deliberate edge capture and local settings | Follow-mode webcam |
| `simulation/core/follow_status.py` | Tracking, braking and hover feedback shared by camera and RViz | Follow runtime and displays |
| `tools/gestures/record_gestures.py` | Records labeled landmark CSV samples | Dataset collection |
| `tools/gestures/train_model.py` | Trains/evaluates the SVM and writes reports/models | Model development |
| `tools/gestures/predict_live.py` | Shows classifier predictions without sending drone commands | Recognition diagnostics |
| `tools/gestures/hand_tracker.py` | Original landmark-only webcam demo | Tracking diagnostics |
| `tools/gestures/gesture_lab.py` | Dataset readiness, candidate training, preview and reversible activation | Tools option 8 |
| `tools/gestures/capture_plan.py` | Guided capture timing, step progress and labels | Recorder and offline checks |

`record_gestures.py` supports single-hand poses (63 features) and joint formation
poses (129 features). Its `clock_positive`/`clock_negative` labels delegate to
`record_clock_gestures.py`, preserving the team's 126-feature clock dataset.
`train_unified_model.py` retains the team's mixed one/two-hand, rotation-augmented
126-feature training workflow. See the [data formats](../data/README.md).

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

## Team additions on 4 November 2026

The team's work this week added the shared continuous formation runtime and moving
3D helix, the automatic nineteen-drone Snake scene, the separate eight-drone
hand-controlled Snake scene, and validated snapshots under `archive/`. These
are active capabilities in the root project; the archived folders are copies.
