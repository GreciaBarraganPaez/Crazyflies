# Recognition models and assets

| File | Format/use |
| --- | --- |
| `gesture_svm_mirrored.joblib` | Preserved 63-feature model used by the working hub launcher |
| `gesture_svm.joblib` | Incoming one-hand model, retained as supplied |
| `gesture_svm_mirrored_rotation.joblib` | Incoming 126-feature combined classifier with mirror/rotation augmentation |
| `two_hand_model.joblib` | Incoming 126-feature clock-positive/negative classifier |
| `gesture_svm_two_hands.joblib` | Optional active 129-feature custom-formation model, created by Gesture Lab activation |
| `candidates/` | Evaluated candidates; not loaded automatically |
| `backups/` | Previous active models retained during activation |
| `hand_landmarker.task` | Required MediaPipe tracking asset, included from the master snapshot |

`app/model_features.py` explicitly handles 63-feature primary models and the
team's 126-feature unified model. Gesture Lab models use the separate 129-feature
normalization including relative hand placement. These schemas remain distinct.

The launcher's previously working model is retained as the default. To preview
the incoming combined model without sending flight commands:

```powershell
python -m app.gesture_sender --hub-preview --model models/gesture_svm_mirrored_rotation.joblib
```

The incoming artifacts were trained with a newer scikit-learn version than the
current Windows environment; their inference API smoke checks pass, but real
camera recognition still needs evaluation. No environment upgrade or automatic
model replacement was performed during integration. Only load trusted local
joblib files.

## Body-follow tracking model

`pose_landmarker_lite.task` is the official versioned Lite pose bundle used by
[MediaPipe Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker).
The pinned source (`float16/1`), byte count and SHA256 are in
`pose_landmarker_lite.json`. It is independent of the gesture SVMs and does not
change their training data. Body mode loads it locally before takeoff.
