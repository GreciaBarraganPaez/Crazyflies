#!/usr/bin/env python3
"""Windows webcam + MediaPipe + mirrored SVM -> optional WSL UDP demo.

Safe default: PREVIEW ONLY. To enable UDP: pass --send, then press E in the
webcam window to enable transmission. X sends a landing request regardless
of whether transmission is enabled (only if --send was specified).
This is not certified or safe for real drone flight.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import socket
import time

import cv2
import joblib
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from app.gesture_features import (
    FEATURE_COLUMNS, PAIR_FEATURE_COLUMNS, PAIR_NORMALIZATION,
    normalize_hand_pair, normalize_landmarks,
)
from app.gesture_gate import StableGestureGate
from app.hand_steering import HandSteering
from app.hand_commands import COMMANDS, SINGLE_POSES, resolve_command, select_pair_command
from app.hub_input import HubInput, global_pose
from app.hub_link import HubLink, discover_host
from app.model_features import LandmarkModelFeatures
from app.two_hand_gesture import detects_wrist_point
from simulation.core.formation_registry import GESTURES_BY_SHAPE, SHAPE_GESTURES

PROJECT_ROOT=Path(__file__).resolve().parent.parent

ACTIONS = {'one': 'takeoff', 'peace': 'front-view heart',
           'three': 'front-view sine curve', 'ok': 'front-view spiral',
           'palm': 'return to grid and land', 'fist': 'return to grid',
           'moon': 'moon phases', 'helix': 'moving 3D helix', 'clock': 'analog clock'}



def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, default=PROJECT_ROOT/'models/gesture_svm_mirrored.joblib')
    p.add_argument('--landmarker', type=Path, default=PROJECT_ROOT/'models/hand_landmarker.task')
    p.add_argument('--camera', type=int, default=0)
    p.add_argument('--threshold', type=float, default=0.8)
    p.add_argument('--hold', type=float, default=0.7, help='Required continuous recognition in seconds')
    p.add_argument('--cooldown', type=float, default=1.5)
    p.add_argument('--send', action='store_true', help='Permit UDP sending (still disabled until E is pressed)')
    p.add_argument('--host', help='Ubuntu WSL IPv4 address, required for --send')
    p.add_argument('--port', type=int, default=5055)
    p.add_argument('--snake-player', action='store_true', help='Enable four hand-position steering zones for the separate playable Snake mode')
    p.add_argument('--two-hands', action='store_true', help='Enable two-hand formation gestures')
    p.add_argument('--pair-model', type=Path, help='Optional custom two-hand classifier path')
    p.add_argument('--hub', action='store_true', help='Unified ground menu, formations, Snake and hand following')
    p.add_argument('--hub-hosts', nargs='+', default=[], help='Additional WSL addresses to probe in hub mode')
    p.add_argument('--hub-preview', action='store_true', help='Camera-only formation preview with the hub global gesture rules; no UDP')
    args = p.parse_args()
    if args.hub_preview:
        if args.send or args.hub: p.error('--hub-preview does not permit --send or --hub')
        args.two_hands = True
    if args.hub:
        args.two_hands = True
        if not args.send or not args.host: p.error('--hub requires --send --host (sending still starts disabled)')
    if args.two_hands and args.snake_player:
        p.error('--two-hands is for formations; use single-hand steering for Snake')
    if args.pair_model and not args.two_hands:
        p.error('--pair-model requires --two-hands')
    actions={**ACTIONS,**({k:'start hand-controlled Snake' for k in ('peace','three','ok')} if args.snake_player else {})}
    if args.two_hands:
        actions['helix'] = 'moving 3D helix'
    if args.snake_player:actions['one']='takeoff / point to steer'
    if args.hub or args.hub_preview:
        actions.update(menu='land and return to menu', arm='arm one takeoff',
                       select_formations='select formations', select_snake='select Snake', select_follow='select hand following')
    if args.send and not args.host:
        p.error('--send requires --host with the IP from `hostname -I` inside Ubuntu')
    if not 0 < args.threshold <= 1 or args.hold < 0.2 or args.cooldown < 0:
        p.error('Invalid threshold/hold/cooldown')
    for path in (args.model, args.landmarker):
        if not path.exists():
            p.error(f'Missing file: {path}')

    artifact = joblib.load(args.model)  # Only load models trained by your own trusted code.
    try: model_features = LandmarkModelFeatures(artifact['feature_columns'])
    except ValueError as error: p.error(str(error))
    model = artifact['model']
    try: model_features.verify(model)
    except Exception as error: p.error('Classifier cannot run in this Python environment: '+str(error))
    if model_features.unified and not args.snake_player: args.two_hands = True
    pair_model = None
    if args.two_hands:
        pair_path = args.pair_model or PROJECT_ROOT / 'models/gesture_svm_two_hands.joblib'
        if args.pair_model or pair_path.exists():
            if not pair_path.is_file():
                p.error(f'Missing file: {pair_path}')
            pair_artifact = joblib.load(pair_path)
            if (pair_artifact.get('feature_columns') != PAIR_FEATURE_COLUMNS
                    or pair_artifact.get('normalization') != PAIR_NORMALIZATION):
                p.error('Feature mismatch: expected a joint two-hand classifier.')
            pair_model = pair_artifact['model']
            classes = set(pair_model.classes_)
            if ('unknown' not in classes or len(classes) < 2
                    or classes - {*GESTURES_BY_SHAPE, 'unknown'}):
                p.error('Two-hand classifier must contain formation labels and an unknown class.')
            print(f'Using two-hand classifier: {pair_path}')
    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(args.landmarker)),
        running_mode=vision.RunningMode.VIDEO, num_hands=2 if args.two_hands else 1,
        min_hand_detection_confidence=0.5, min_tracking_confidence=0.5,
    )
    if args.hub:
        host = discover_host([args.host, *args.hub_hosts], args.port)
        if host is None: p.error('Hub did not answer. Wait for Listening on UDP in terminal 1 and retry the webcam.')
        args.host = host
        print(f'Hub handshake verified at {args.host}:{args.port}')
    cam = cv2.VideoCapture(args.camera)
    if not cam.isOpened():
        p.error(f'Cannot open camera {args.camera}')

    enabled = False
    gate_labels = COMMANDS if args.two_hands else SINGLE_POSES
    if args.snake_player:
        gate_labels = gate_labels - {'moon'}
    gate = StableGestureGate(args.hold, args.cooldown, known=gate_labels)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    hub = HubLink(udp, (args.host, args.port)) if args.hub else None
    hub_input = HubInput(args.hold, args.cooldown)
    preview_context = dict(session='camera-preview', epoch=0, mode='formations', phase='active', state='preview', armed=False)
    start = time.monotonic()
    prev_ms = -1
    last_action = 'none'
    steering=HandSteering()
    try:
        with vision.HandLandmarker.create_from_options(options) as detector:
            while True:
                ok, frame = cam.read()
                if not ok:
                    print('Camera frame unavailable; stopping.')
                    break
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                now = time.monotonic()
                if hub: hub.tick(now)
                hub_status = hub.status if hub and hub.fresh(now) else None
                if args.hub_preview: hub_status = preview_context
                if hub and hub_status is None: hub_input = HubInput(args.hold, args.cooldown)
                snake_control = args.snake_player or bool(hub_status and hub_status['mode'] == 'snake')
                follow_control = bool(hub_status and hub_status['mode'] == 'follow')
                timestamp_ms = max(int((now - start) * 1000), prev_ms + 1)
                prev_ms = timestamp_ms
                result = detector.detect_for_video(mp_image, timestamp_ms)
                label, score = 'no hand', 0.0
                hand_x=hand_y=None
                predictions = []
                prediction, pair_score = None, 0.0
                for hand in result.hand_landmarks:
                    hand_x=1-sum(hand[i].x for i in (0,5,9,13,17))/5
                    hand_y=sum(hand[i].y for i in (0,5,9,13,17))/5
                    height, width = frame.shape[:2]
                    for lm in hand:
                        cv2.circle(frame, (int(lm.x * width), int(lm.y * height)), 3,
                                   (0, 255, 0), -1)
                    try:
                        features = model_features.encode([hand]).reshape(1, -1)
                        probs = model.predict_proba(features)[0]
                        idx = int(probs.argmax())
                        score = float(probs[idx])
                        raw_label = str(model.classes_[idx])
                        label = GESTURES_BY_SHAPE.get(raw_label,raw_label) if score >= args.threshold else 'uncertain'
                        if model_features.unified and raw_label == 'clock': label = 'uncertain'
                    except ValueError:
                        label = 'invalid hand'
                        score = 0.0
                    predictions.append((label, score))
                    wrist = hand[0]
                    cv2.putText(frame, f'{label} {score:.2f}',
                                (max(0, int(wrist.x*width)-30), max(20, int(wrist.y*height))),
                                cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 255), 1)
                if args.two_hands:
                    label = resolve_command([pose for pose, _ in predictions])
                    score = min((confidence for _, confidence in predictions), default=0.0)
                    global_command = global_pose([pose for pose, _ in predictions]) if hub or args.hub_preview else None
                    if global_command:
                        label = global_command
                    formation_context = not hub or hub_status and hub_status['mode'] == 'formations'
                    if label not in {'palm','fist','menu','arm'} and formation_context and detects_wrist_point(result.hand_landmarks):
                        label,score = 'clock',1.
                    if (pair_model is not None and len(predictions) == 2 and label not in {'palm', 'fist', 'menu', 'arm'}
                            and (not hub or hub_status and hub_status['mode'] == 'formations')):
                        builtin = label
                        prediction, pair_score = None, 0.0
                        try:
                            features = normalize_hand_pair(result.hand_landmarks)
                        except ValueError:
                            pass
                        else:
                            probs = pair_model.predict_proba(features.reshape(1, -1))[0]
                            idx = int(probs.argmax())
                            pair_score = float(probs[idx])
                            prediction = str(pair_model.classes_[idx])
                        label = select_pair_command(builtin, prediction, pair_score, set(pair_model.classes_), args.threshold)
                        if label != builtin: score = pair_score
                # The same formation can have a one-hand and a two-hand pose.
                pose_description = label
                if (prediction in GESTURES_BY_SHAPE and pair_score >= args.threshold
                        and label == GESTURES_BY_SHAPE[prediction]):
                    pose_description = prediction+' (two hands)'
                    score = pair_score
                source = len(predictions) if pair_model is not None and label in SHAPE_GESTURES else None
                event = (hub_input.update(label, now, hub_status, source=source) if hub_status else None) if hub or args.hub_preview else gate.accept(label, now, source=source)
                if snake_control:
                    turn=steering.update(hand_x,hand_y,now,pointing=label=='one' and enabled)
                    if turn and args.send and enabled:
                        if hub: hub.command(turn, now)
                        else: udp.sendto(turn.encode('ascii'),(args.host,args.port))
                        last_action='steer '+turn
                if snake_control or follow_control:
                    # Mirror interactive control displays; retain trained input coordinates.
                    frame=cv2.flip(frame,1)
                    h,w=frame.shape[:2]
                    if snake_control:
                        cv2.rectangle(frame,(int(.32*w),int(.32*h)),(int(.68*w),int(.68*h)),(255,180,0),2)
                if follow_control and enabled and len(predictions) == 1 and label == 'one':
                    hub.track((hand_x, hand_y), now)
                if event is not None:
                    last_action = f'{pose_description if event == label else event} -> {actions[event]}'
                    if args.send and enabled:
                        if hub: hub.command(event, now)
                        else: udp.sendto(event.encode('ascii'), (args.host, args.port))
                        print('SENT:', last_action)
                    else:
                        print('PREVIEW:', last_action)
                status = 'SENDING ON' if args.send and enabled else 'PREVIEW ONLY'
                cv2.putText(frame, f'{status} | gesture: {pose_description} ({score:.2f})',
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 240, 0), 2)
                cv2.putText(frame, f'Last stable: {last_action}', (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(frame, 'E: enable/disable UDP | X: land | Q: quit',
                            (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                if snake_control:
                    cv2.putText(frame,'Point one finger: move LEFT / RIGHT / UP / DOWN; center = straight',
                                (10,120),cv2.FONT_HERSHEY_SIMPLEX,.48,(255,210,80),1)
                    for text,x,y in (('UP',w//2-15,145),('DOWN',w//2-25,h-15),
                                     ('LEFT',15,h//2),('RIGHT',w-65,h//2)):
                        cv2.putText(frame,text,(x,y),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,210,80),2)
                if args.two_hands and not hub:
                    hint = ('Trained two-hand formations | Palm = LAND' if pair_model is not None
                            else 'Two peace = MOON | Two OK = HELIX | Palm = LAND')
                    cv2.putText(frame, hint,
                                (10, 120), cv2.FONT_HERSHEY_SIMPLEX, .5, (255, 210, 80), 1)
                if hub or args.hub_preview:
                    hint = ('Connecting to hub...' if hub_status is None else
                            'MENU: 1 formations | 2 Snake | 3 follow' if hub_status['mode'] == 'menu' else
                            f'{hub_status["mode"].upper()} | {hub_status["state"]} | armed={hub_status["armed"]}')
                    cv2.putText(frame, hint, (10, 155), cv2.FONT_HERSHEY_SIMPLEX, .52, (255, 210, 80), 1)
                    cv2.putText(frame, 'Two fists: land / MENU | Two index fingers: ARM',
                                (10, 180), cv2.FONT_HERSHEY_SIMPLEX, .50, (255, 210, 80), 1)
                    message = 'Release hands briefly to accept a new command' if hub_input.blocked else (hub_status or {}).get('message', '')
                    cv2.putText(frame, message[:95], (10, 205), cv2.FONT_HERSHEY_SIMPLEX, .44, (255, 255, 255), 1)
                cv2.imshow('SwarmGesture - simulation gestures', frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord('q'), ord('Q'), 27):
                    break
                if key in (ord('e'), ord('E')):
                    enabled = (not enabled) if args.send else False
                    gate = StableGestureGate(args.hold, args.cooldown, known=gate_labels)
                    hub_input = HubInput(args.hold, args.cooldown)
                    if hub: hub.disable()
                    steering=HandSteering()
                    print('UDP sending', 'enabled' if enabled else 'disabled')
                if key in (ord('x'), ord('X')):
                    enabled = False
                    gate = StableGestureGate(args.hold, args.cooldown, known=gate_labels)
                    hub_input = HubInput(args.hold, args.cooldown)
                    if hub: hub.disable()
                    steering=HandSteering()
                    if args.send:
                        if hub: hub.command('palm', now)
                        else: udp.sendto(b'palm', (args.host, args.port))
                        print('KEYBOARD X: sent controlled-landing request; transmission disabled')
                    else:
                        print('KEYBOARD X: preview-only, no network command sent')
    finally:
        if args.send:
            # A final best-effort landing request; UDP delivery is not guaranteed.
            if hub: hub.command('palm', time.monotonic())
            else: udp.sendto(b'palm', (args.host, args.port))
        udp.close()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
