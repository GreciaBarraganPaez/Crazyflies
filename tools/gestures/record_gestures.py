"""Capture labeled MediaPipe landmarks from a live webcam.

Examples (from repository root):
    python tools/gestures/record_gestures.py --label palm --person p01
    python tools/gestures/record_gestures.py --label peace --person p02 --session morning

R: toggle recording (one sample every --interval seconds)
Q/Esc: quit

Only normalized landmarks and metadata are saved.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
import os
from pathlib import Path
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

import sys
PROJECT_ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(PROJECT_ROOT))
from app.gesture_features import (
    FEATURE_COLUMNS, PAIR_FEATURE_COLUMNS, normalize_hand_pair, normalize_landmarks,
)
from app.hand_commands import SINGLE_POSES
from simulation.core.formation_registry import FORMATIONS
from tools.gestures.capture_plan import CapturePlan
from tools.gestures.recording_store import RecordingStore

LABELS = (*sorted(SINGLE_POSES | set(FORMATIONS)), "clock_positive", "clock_negative", "unknown")
PENDING_PAIR_LABELS = ("interlocking_circles",)
METADATA_COLUMNS = ["label", "person_id", "session_id", "handedness", "captured_utc"]


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="Pose label, or formation name in two-hand mode")
    parser.add_argument("--two-hands", action="store_true", help="Record joint two-hand poses")
    parser.add_argument("--person", required=True, help="Anonymous participant ID, e.g. p01")
    parser.add_argument("--session", help="Session ID; guided recordings generate a fresh ID by default")
    parser.add_argument("--guided", action="store_true", help="Guide a formation pose and negative examples in one two-hand session")
    parser.add_argument('--unknown-only',action='store_true',help='Guided other-pose examples only; keep the existing formation recordings')
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--interval", type=float, default=0.4, help="Seconds between saved frames")
    parser.add_argument("--model", default=str(PROJECT_ROOT/"models/hand_landmarker.task"), help="MediaPipe .task model path")
    parser.add_argument("--output", default=None, help="Optional CSV path")
    args = parser.parse_args()
    if args.unknown_only and not args.guided: parser.error('--unknown-only requires --guided')
    if args.guided:
        args.two_hands = True
        if args.label not in FORMATIONS or args.output:
            parser.error('--guided needs a formation label and uses the default dataset paths')
    if args.session is None:
        args.session = datetime.now(timezone.utc).strftime('capture-%Y%m%dT%H%M%S%f') if args.guided else 's01'
    labels = (*FORMATIONS, *PENDING_PAIR_LABELS, "unknown") if args.two_hands else LABELS
    if args.label not in labels:
        parser.error(f"--label must be one of: {', '.join(labels)}")
    if args.interval <= 0:
        parser.error("--interval must be greater than zero")
    if not args.person.strip() or not args.session.strip():
        parser.error("--person and --session cannot be empty")
    return args


def append_sample(path: Path, row: dict, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        if is_new:
            writer.writeheader()
        writer.writerow(row)
        f.flush()
        os.fsync(f.fileno())


def session_counts(paths, person, session):
    counts = Counter()
    for path in paths:
        if not path.is_file() or not path.stat().st_size: continue
        with path.open(newline='', encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                if row.get('person_id') == person and row.get('session_id') == session:
                    counts[row['label']] += 1
    return counts


def verify_saved_counts(before, expected, paths, person, session):
    after = session_counts(paths, person, session)
    actual = Counter({label: after[label]-before[label] for label in before.keys() | after.keys()})
    if actual != expected:
        raise RuntimeError(f'Recording save mismatch: attempted {dict(expected)}, found {dict(actual)} new rows. '
                           'Existing files are retained. Check synchronization before recording again.')
    return actual


def main():
    args = arguments()
    if args.label in ('clock_positive','clock_negative'):
        import runpy
        runpy.run_path(str(PROJECT_ROOT/'tools/gestures/record_clock_gestures.py'),run_name='__main__')
        return
    hand_count = 2 if args.two_hands else 1
    feature_columns = PAIR_FEATURE_COLUMNS if args.two_hands else FEATURE_COLUMNS
    columns = [*METADATA_COLUMNS, *feature_columns]
    dataset = "landmarks_two_hands" if args.two_hands else "landmarks"
    if args.label in PENDING_PAIR_LABELS:
        dataset = "landmarks_two_hands_pending"
    model = Path(args.model)
    if not model.is_file():
        raise SystemExit(
            f"Missing {model}. Download hand_landmarker.task using the command in README.md."
        )
    outfile = (
        Path(args.output)
        if args.output
        else PROJECT_ROOT / "data" / dataset / args.person / f"{args.label}.csv"
    )
    plan = CapturePlan(args.label, args.interval, unknown_only=args.unknown_only) if args.guided else None
    def output_for(label): return outfile.with_name(label+'.csv') if plan else outfile
    paths = [output_for(args.label), output_for('unknown')] if plan else [outfile]
    for path in paths:
        if path.is_file() and path.stat().st_size:
            with path.open(newline="", encoding="utf-8") as f:
                if next(csv.reader(f), None) != columns:
                    raise SystemExit(f"Incompatible CSV header in {path}. Choose a different output path.")

    before = session_counts(paths, args.person, args.session)
    expected = Counter()
    opts = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=hand_count,
        min_hand_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    cam = cv2.VideoCapture(args.camera)
    if not cam.isOpened():
        raise SystemExit(f"Cannot open camera {args.camera}")
    store = RecordingStore({args.label:output_for(args.label),
                            **({'unknown':output_for('unknown')} if plan else {})}, columns)

    recording = False
    saved = 0
    last_capture = -float("inf")
    t0 = time.monotonic()
    last_timestamp_ms = -1

    print(f"Label: {args.label} | participant: {args.person} | file: {outfile}")
    print(f'Session: {args.session}')
    if args.unknown_only: print('OTHER POSES ONLY: do not make Heart. Your Heart examples are already saved.')
    print(f'Local recovery file: {store.path}; dataset files are merged on exit.')
    if plan: print('Guided capture: R starts a 3-second countdown; N advances a completed step. No drone commands are sent.')
    print("R = start/pause, Q/Esc = quit. Move/rotate hand slightly to diversify samples.")
    try:
        with vision.HandLandmarker.create_from_options(opts) as detector:
            while True:
                ok, image_bgr = cam.read()
                if not ok:
                    print("Camera frame unavailable")
                    break

                image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
                now = time.monotonic()
                timestamp_ms = max(int((now - t0) * 1000), last_timestamp_ms + 1)
                last_timestamp_ms = timestamp_ms
                result = detector.detect_for_video(mp_image, timestamp_ms)
                hands = result.hand_landmarks

                if hands:
                    h, w = image_bgr.shape[:2]
                    for hand in hands:
                        for lm in hand:
                            cv2.circle(image_bgr, (int(lm.x * w), int(lm.y * h)), 3, (0, 255, 0), -1)
                    capture = (plan.recording and not plan.complete and now >= plan.ready_at) if plan else recording
                    if len(hands) == hand_count and capture and now - last_capture >= args.interval:
                        try:
                            features = (
                                normalize_hand_pair(hands) if args.two_hands else normalize_landmarks(hands[0])
                            )
                        except ValueError:
                            pass
                        else:
                            capture_label = plan.accept(now, True) if plan else args.label
                            if capture_label is None: continue
                            handedness = "both" if args.two_hands else "unknown"
                            if not args.two_hands and result.handedness and result.handedness[0]:
                                handedness = result.handedness[0][0].category_name
                            row = {
                                "label": capture_label,
                                "person_id": args.person,
                                "session_id": args.session,
                                "handedness": handedness,
                                "captured_utc": datetime.now(timezone.utc).isoformat(),
                                **dict(zip(feature_columns, map(float, features))),
                            }
                            store.append(row)
                            expected[capture_label] += 1
                            saved += 1
                            last_capture = now

                active_recording = plan.recording if plan else recording
                state = "RECORDING" if active_recording else "PAUSED"
                if active_recording and len(hands) != hand_count:
                    state = f"WAITING FOR {hand_count} HANDS"
                display_label = plan.step.label if plan and not plan.done else args.label
                cv2.putText(image_bgr, f"{display_label} | {state} | saved: {saved}",
                            (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 0), 2)
                cv2.putText(image_bgr, "R: record/pause | Q/Esc: exit",
                            (10, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                if plan:
                    hint = 'Session complete. Q to exit; record another session after a break.' if plan.done else plan.step.hint
                    progress = 'DONE' if plan.done else f'Step {plan.index+1}/{len(plan.steps)} | {plan.step.label}: {plan.counts[plan.index]}/{plan.step.samples}'
                    if not plan.done and plan.recording and now < plan.ready_at:
                        progress += f' | starts in {max(1,int(plan.ready_at-now)+1)}'
                    if plan.complete and not plan.done: progress += ' | N for next step'
                    cv2.putText(image_bgr,progress,(10,100),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,220,255),1)
                    cv2.putText(image_bgr,hint,(10,130),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
                cv2.imshow("SwarmGesture â€” record landmarks", image_bgr)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")):
                    break
                if key in (ord("r"), ord("R")):
                    if plan: plan.toggle(now)
                    else: recording = not recording
                    last_capture = -float("inf")
                if plan and key in (ord('n'),ord('N')): plan.advance()
    finally:
        cam.release()
        cv2.destroyAllWindows()
        store.publish(expected)
        counts = verify_saved_counts(before, expected, paths, args.person, args.session)
        print(f"Verified {sum(counts.values())} new saved samples: {dict(counts)}; dataset: {outfile.parent}")


if __name__ == "__main__":
    main()
