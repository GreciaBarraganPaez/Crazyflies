# Custom formation gestures

The next milestone is a **two-hand heart pose -> heart formation**. The gesture
lab provides a repeatable recording/evaluation workflow. The current hub and
its global gestures keep working while a new model is developed. A real heart
gesture has not been trained until you record its examples.

Other formations may use one-hand poses. This lab menu focuses on joint two-hand
models; use the ordinary recorder for single-hand formation labels, as described
in [the dataset guide](../data/README.md). Both formats and existing recordings
are retained in the integrated repository.

## Open the lab

Land first, then close only the normal webcam with **Q** so the camera is free.
Open **SwarmGesture-Tools.cmd**, option **8**. The ROS/RViz and status terminals
can remain open. The lab recorder and preview do not send drone commands.

From a project-root terminal, the same menu is available with:

```powershell
python tools/gestures/gesture_lab.py
```

## Record two sessions

Choose **1 Record**. In the camera window, press **R** to start a three-second
countdown. Each step pauses automatically after 30 saved samples. Press **N**
to advance, then **R** when you are ready for the next step:

| Step | What to show |
| --- | --- |
| 1 | Make a heart with both hands; vary its angle slightly |
| 2 | The same heart pose at different positions and distances |
| 3 | Other poses: two fists, two index fingers, palms |
| 4 | Two peace signs and two OK signs |
| 5 | Near misses and transitions between poses |

Both hands must be tracked; invalid/missing hands do not produce samples.
One full run saves 60 heart and 90 unknown examples, using a fresh session ID.
Only landmarks and metadata are saved. **Q** closes the recorder.

Repeat option 1 after a break, changing your position or lighting and forming
the pose again. Separate sessions let evaluation test examples from a different
recording instead of nearby frames from the training recording. A second person
is a later evaluation milestone.

Existing Moon and pending interlocking-circle recordings are preserved. Labels
without enough independent sessions are listed as incomplete and excluded from
the lab candidate. They are not deleted or relabeled.

## Train, preview, enable

**2 Dataset status** shows sample/session counts. Each class needs at least two
sessions containing 30 valid examples each. **3 Train candidate** includes every
ready formation plus unknown, reserves half of the independent session groups
for evaluation, and writes:

- `models/candidates/gesture_svm_two_hands.joblib`
- `reports/two_hands_candidate/evaluation.json`
- `reports/two_hands_candidate/evaluation.txt` and `confusion_matrix.png`

The active model is unchanged during training. Model accuracy on actual hands
depends on the collected examples; synthetic pipeline tests are not recognition
performance evidence.

**4 Preview** opens a camera-only formation view with the same palm, fist,
two-fist menu and two-index arming priorities as the hub. Briefly remove your
hands to clear the release barrier, then test the heart, ordinary poses and
the reserved gestures. If the heart displays ARM, MENU or LAND, adjust the pose
or collect clearer examples; the formation classifier cannot override those
global commands. The preview does not change the real hub's mode.

**5 Enable candidate** checks its matching evaluation and backs up any active
two-hand model before replacing it. The pilot gate requires 90% held-out accuracy
and 80% recall per label at the live 0.80 confidence threshold. It also refuses
to drop an existing trained formation. These are development thresholds, not a
claim of performance across new people or environments. Test the candidate in
preview before enabling it. Restart only the webcam to load the enabled model:

```powershell
python -m app.gesture_sender --hub --send --host 127.0.0.1
```

Then press **E**. Use the hub normally; the custom heart selects Heart in
formation mode. Single-hand controls remain available. A partial model retains
the built-in Moon/Helix combinations for formations it has not been trained on.
For a covered formation, the custom model supplies its two-hand recognition.

## Extend to the other formations

Use the same workflow with a different target:

```powershell
python tools/gestures/gesture_lab.py --formation helix
```

Choose one comfortable, distinct pose per formation and record it consistently.
All ready labels share the next candidate. Takeoff, landing, the mode menu and
arming remain reserved; they are not trained as formation labels.

The menu also exposes individual actions for development:

```powershell
python tools/gestures/gesture_lab.py status
python tools/gestures/gesture_lab.py record --formation heart
python tools/gestures/gesture_lab.py train
python tools/gestures/gesture_lab.py preview
python tools/gestures/gesture_lab.py activate
```

The lower-level recorder/trainer commands remain available. Their original
defaults are unchanged; use the lab to keep candidate files separate from live
models and get the readiness/evaluation checks automatically.
