# Analog clock formation

The clock is a simulation-only formation selected by a two-hand wrist-pointing gesture:

- one hand is closed;
- the index finger of the other hand points at that wrist;
- the gesture must remain stable long enough for the gesture gate.

The merged hub supports this wrist-point pattern in formation mode. It reserves
the existing palm, two-fist menu and two-index arming gestures first. The face
shows the local time captured at startup. Its bottom is 1.3 m above the ground.
Clock entry and exit use complete-curve-certified depth routes through the
airborne grid. The five looping animations retain their direct joined changes.
The old clock-specific bypass of the spacing check has been removed.

## Implementation

| Component | Role |
| --- | --- |
| `app/two_hand_gesture.py` | Generic two-hand wrist-pointing detector used by clock recognition |
| `app/two_hand_features.py` | 126-column paired-hand normalization |
| `simulation/formations/clock.py` | Clock-face geometry and local-time hand positions |
| `simulation/core/formation_registry.py` | Registers `clock` as a formation and gesture |
| `tools/gestures/record_clock_gestures.py` | Records `clock_positive` and `clock_negative` paired samples (the main recorder delegates these labels) |
| `tools/gestures/train_two_hand_model.py` | Trains the paired-hand clock SVM using its default options |
| `models/two_hand_model.joblib` | Paired-hand model; the default training data is currently clock-specific |
| `reports/clock/` | Evaluation text and confusion matrix |

The historical clock SVM and its reports are retained. The default hub uses
the explicit wrist-point detector alongside the existing single-hand classifier.
The team's 126-feature unified model can also be selected with the sender's
`--model` argument; it is distinct from the 129-feature gesture-lab model.

## Data collection

Run from the project root:

```powershell
.\.venv\Scripts\python.exe tools\gestures\record_gestures.py --label clock_positive --person p01 --session wrist-clock-03
.\.venv\Scripts\python.exe tools\gestures\record_gestures.py --label clock_negative --person p01 --session wrist-clock-03
```

Use `R` to start/pause recording and `Q` or `Esc` to exit. Positive and negative examples should be recorded in each session. The paired data is stored in `data/landmarks/<person>/clock_pairs.csv`.

## Training and evaluation

Random evaluation:

```powershell
.\.venv\Scripts\python.exe tools\gestures\train_two_hand_model.py --mode random
```

Session-held-out evaluation:

```powershell
.\.venv\Scripts\python.exe tools\gestures\train_two_hand_model.py --mode session
```

The current session evaluation is recorded in `reports/clock/evaluation.txt`. It reports train/test accuracy, the generalization gap, precision, recall, F1-score and a confusion matrix.

## Current limitations

The clock uses the local `Europe/Berlin` timezone by default and calculates the hands when the formation starts. The hand geometry is checked for resting separation, but its entry path is time-dependent and is not certified for physical flight. Keep the clock in simulation until time-varying entry and transition routes receive a full safety check.
