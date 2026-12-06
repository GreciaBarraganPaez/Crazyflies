# Custom formation gestures

The next milestone is a **two-hand heart pose -> heart formation**. The gesture
lab provides a repeatable recording/evaluation workflow. The current hub and
its global gestures keep working while a new model is developed. A real heart
gesture has not been trained until you record its examples.

Other formations may use one-hand poses. This lab menu focuses on joint two-hand
models; use the ordinary recorder for single-hand formation labels, as described
in [the dataset guide](../data/README.md). Both formats and existing recordings
are retained in the integrated repository.

The agreed [gesture map](gesture-map.md) keeps the current one-hand shortcuts,
Moon/Helix combinations and wrist-point Clock. Custom poses are added gradually.

## Open the lab

Land first, then close only the normal webcam with **Q** so the camera is free.
Open **SwarmGesture-Tools.cmd**, option **8**. The ROS/RViz and status terminals
can remain open. The lab recorder and preview do not send drone commands.

From a project-root terminal, the same menu is available with:

```powershell
python tools/gestures/gesture_lab.py
```

The menu starts by showing recording readiness and the next step for the selected
formation. Missing optional two-hand labels do not prevent using existing controls.
Choose **7 Gesture map** for the default hub controls. Choose **6 Preview current
controls** to test the current live model(s) without training or enabling a candidate.
The webcam also prints its guide, accounting for custom labels it actually loads.

```powershell
python tools/gestures/gesture_lab.py controls
python tools/gestures/gesture_lab.py preview-current
```

Both preview choices send no drone commands. They use a formation context, so
ARM/MENU are displayed for testing rather than switching modes. Close the preview
before recording or reopening the normal webcam.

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

Each new recording is flushed into a separate recovery session under
`%LOCALAPPDATA%/SwarmGesture/recordings/` before it is published into the synced
project dataset. The terminal prints the recovery path. On exit, the recorder
merges the verified session with the existing CSVs and checks the resulting
rows; it retains the recovery file and initial dataset snapshots. Source
recordings are not discarded if publishing fails. Earlier recordings made
before this storage change do not have these recovery files.

During `unknown` steps, change away from a valid Heart pose. Use clearly
different poses first. Near misses are useful only when their visible shape
or hand spacing consistently differs from what you label Heart. Labelling
essentially the same pose both Heart and unknown teaches contradictory rules.

If Heart is already recorded and only other-pose data is missing, use lab option
**8 Record other poses only**, or `python tools/gestures/gesture_lab.py record-unknown`.
It guides three steps of clearly different poses, saving 90 unknown samples
under a new session ID. It does not record Heart again.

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

Lab training augments the training partition with horizontal reflections and
image-plane rotations of -30, -15, +15 and +30 degrees, including reflected
rotations (ten versions including the original). For two hands, this also
updates relative wrist positions, hand ordering and scale ratios. Evaluation
uses only original samples from held-out sessions. Reflected/rotated copies
never count as additional independent recording sessions. Normalization already
removes absolute position and common scale; arbitrary zoom/translation of these
normalized features adds no useful examples. These transforms do not simulate
new lighting, occlusion or out-of-plane hand rotation.

Reports record the transforms and original/fitted training and test counts.
Candidate artifacts retain this augmentation metadata; source recordings and
the active model remain unchanged. The ordinary trainer also exposes the flags:

```powershell
python tools/gestures/train_model.py --two-hands --mirror-augment --rotate-augment --mode session --labels heart unknown --model models/candidates/gesture_svm_two_hands.joblib --reports reports/two_hands_candidate
```

For controlled comparisons, `--rotation-degrees -15 15` limits augmentation to
gentler rotations. `--test-session person:session_id` fixes the original test
session for both variants. Reports identify the exact train/test sessions.
Inspect label consistency before asking for more data or adding transforms.

The active model is unchanged during training. Model accuracy on actual hands
depends on the collected examples; synthetic pipeline tests are not recognition
performance evidence.

**4 Preview** opens a camera-only formation view with the same ignored palm/single
fist inputs and two-fist menu priority as the hub. Change pose to clear the mode barrier,
then test the heart, ordinary poses and
the other gestures. If Heart displays MENU, adjust the pose or collect clearer
examples; the formation classifier cannot override two fists. The preview does
not change the real hub's mode or launch drones.

When a custom pair model is loaded, labels beside each wrist are prefixed
`Control:`. They are individual control predictions, not the combined formation.
The separate `Two-hand pose:` line shows joint recognition and its confidence,
including when a reserved control takes priority. A second line distinguishes
low confidence, another pose, missing hands and a control override. This view
helps diagnose recognition; it does not lower the threshold or enable a model.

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
takeoff remain reserved; they are not trained as formation labels.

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
