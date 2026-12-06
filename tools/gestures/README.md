# Gesture development tools

For guided recording and candidate evaluation, use **SwarmGesture-Tools.cmd
option 8**, or `python tools/gestures/gesture_lab.py`. Start with the
[two-hand heart walkthrough](../../docs/gesture-lab.md). Close the normal webcam
before recording. The lab keeps candidate models separate from the active model.
Option **6 Preview current controls** works before a candidate is trained;
option **7 Gesture map** lists the hub controls. Candidate preview remains option 4.
Lab candidate training mirrors and rotates training samples after splitting
sessions; held-out examples stay untouched. These flags are also available on
`train_model.py`: `--mirror-augment --rotate-augment`, including joint two-hand
poses. See [augmentation details](../../docs/gesture-lab.md#train-preview-enable).

These utilities support dataset collection, training and debugging. The live
input app is in `app/`; normal startup does not run these tools.

From the project root:

```powershell
python tools/gestures/hand_tracker.py
python tools/gestures/predict_live.py --model models/gesture_svm_mirrored.joblib
python tools/gestures/record_gestures.py --label peace --person p02 --session s01
python tools/gestures/train_model.py --help
```

The tracker shows landmarks, the prediction preview shows classifier labels,
and the recorder writes landmark CSV files. Training writes classifier and
evaluation artifacts; use it deliberately when changing the dataset. This
cleanup did not run training or change any collected samples.

All tools locate the MediaPipe asset at `models/hand_landmarker.task`.
Recorder/trainer defaults resolve to the project's data/model/report folders.

One-hand formation names are accepted by the ordinary recorder. The sender maps
trained labels such as `heart`, `sine` and `spiral` to their existing commands.
The team's clock-pair recorder is retained as `record_clock_gestures.py`, and
the combined 126-feature/mirror/rotation trainer as `train_unified_model.py`.
The main trainer keeps 63-feature and 129-feature jobs separate from those paired
files. See [recording schemas](../../data/README.md) and [models](../../models/README.md).

## Train a two-hand formation gesture

For example, hold your hands together in a heart shape while recording `heart`.
Use any existing formation name (`heart`, `sine`, `spiral`, `moon`, or `helix`).
Run these commands from the project root:

```powershell
python tools/gestures/record_gestures.py --two-hands --label heart --person p01 --session s01
python tools/gestures/record_gestures.py --two-hands --label unknown --person p01 --session s01
```

Press **R** to start or pause and **Q** to quit. Keep both hands visible.
Vary the position, distance and angle, and record several comfortable variations
of the pose. For `unknown`, record other two-hand poses and near misses.
Repeat for each label in a separate session (for example, `s02`), then run:

```powershell
python tools/gestures/train_model.py --two-hands --mode session
python -m app.gesture_sender --two-hands
```

The preview shows the recognized command once the pose meets the normal hold
and confidence settings. Training writes the model to
`models/gesture_svm_two_hands.joblib` and evaluation files to `reports/two_hands`.
The normal animation-preview launcher loads the model automatically on startup.
Include Moon and Helix recordings if you want custom poses for those formations.
A partial model retains built-in two-hand commands for formations it does not
cover. Record each custom formation and `unknown` across separate sessions.

## Trigger Moon with one or two hands

Record a distinct one-hand Moon pose, such as a curved C shape. A single
peace sign still triggers Heart.

```powershell
python tools/gestures/record_gestures.py --label moon --person p01 --session s01
python tools/gestures/train_model.py --mode random --mirror-augment --model models/gesture_svm_mirrored.joblib --reports reports/mirrored
python -m app.gesture_sender --two-hands
```

Press **R** in the recorder to start saving and **Q** to finish. The training
command updates the launcher's single-hand model using the existing dataset
and the new Moon samples. The random split is a smoke test. For a session
holdout, record every label across separate sessions and use `--mode session`.

In the preview, show the new pose with your other hand out of view. For
two-hand Moon, show two peace signs with the built-in mapping or use your
recorded Moon pose if a joint model trained on `moon` is installed.
