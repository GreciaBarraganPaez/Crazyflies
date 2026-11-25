# Gesture recordings

Recordings from both branches are kept in Git. New formations do not all require
two hands. Heart has a custom two-hand pose; existing one-hand controls and the
single-hand Moon samples are preserved.

| Location/schema | Purpose | Tools |
| --- | --- | --- |
| `landmarks/<person>/<pose>.csv`, 63 coordinates | One-hand labels, including the team's second participant and Moon | `record_gestures.py`, `train_model.py` |
| `landmarks/<person>/clock_pairs.csv`, 126 coordinates | Clock-positive/negative pairs in the team's original hand order | `record_clock_gestures.py`, `train_two_hand_model.py` |
| `landmarks_two_hands/<person>/<formation>.csv`, 129 features | Two hand poses plus relative wrist position and scale | Guided recorder and Gesture Lab |
| `landmarks_two_hands_pending/` | Preserved experiments without an implemented formation mapping | Excluded from automatic training |

Each CSV also stores label, anonymous person/session IDs, capture time and
handedness metadata. The 126- and 129-feature formats are not interchangeable.
The runtime validates model schemas instead of guessing from feature counts.

`train_unified_model.py` retains the team's combined workflow: it pads one-hand
rows into 126 columns and reads the original paired files. The ordinary
single-hand trainer keeps those paired files separate.

To record a one-hand formation pose, for example:

```powershell
python tools/gestures/record_gestures.py --label moon --person p01 --session moon-s02
```

Formation-name labels such as `heart`, `sine`, `spiral` and `helix` are also
accepted. A model trained with those labels maps them to the existing formation
commands. Changing a pose requires training and evaluating the corresponding
model; saving CSV rows alone does not change live recognition.

Keep one consistent pose per label and retain separate sessions for evaluation.
Unknown examples must not deliberately duplicate valid poses in the same model.
No recording was relabeled or synthesized during branch integration.
