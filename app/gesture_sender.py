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
from app.pointing_direction import pointing_direction, snake_pose, snake_pointer_kind, menu_pose, PointingSteering
from app.hand_tracking import hand_position
from app.camera_capture import CameraCapture
from app.drone_view import ScenePreview
from app.gesture_practice import GesturePractice
from app.follow_selection import FollowSelection
from app.body_tracking import BodyTracker, MODEL_PATH as BODY_MODEL_PATH
from app.hand_commands import COMMANDS, SINGLE_POSES, resolve_command, select_pair_command, pair_feedback
from app.hub_input import HubInput, global_pose
from app.hub_link import HubLink, discover_host
from app.model_features import LandmarkModelFeatures
from app.two_hand_gesture import detects_wrist_point
from app.control_guide import print_control_guide
from app.hub_dashboard import HubDashboard, panel_state, render_camera, CAMERA_TITLE
from app.follow_calibration import CameraRange, CalibrationWizard, calibration_allowed
from simulation.core.follow_status import follow_message, follow_instruction
from simulation.core.formation_registry import GESTURES_BY_SHAPE, SHAPE_GESTURES

PROJECT_ROOT=Path(__file__).resolve().parent.parent

ACTIONS = {'one': 'takeoff', 'peace': 'front-view heart',
           'three': 'front-view sine curve', 'ok': 'front-view spiral',
           'palm': 'return to grid and land', 'fist': 'return to grid',
           'moon': 'moon phases', 'helix': 'moving 3D helix', 'circle': 'rotating circle',
           'clock': 'analog clock'}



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
    p.add_argument('--snake-player', action='store_true', help='Enable the separate playable Snake mode')
    p.add_argument('--snake-steering',choices=('gesture','position'),default='gesture',help='Pointing direction by default; optional previous hand-position zones')
    p.add_argument('--two-hands', action='store_true', help='Enable two-hand formation gestures')
    p.add_argument('--pair-model', type=Path, help='Optional custom two-hand classifier path')
    p.add_argument('--hub', action='store_true', help='Unified ground menu, formations, Snake and hand following')
    p.add_argument('--camera-overlay', action='store_true', help='Use the previous camera-only layout instead of the integrated hub window')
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
                       select_formations='start formations and take off', select_snake='start Snake and take off', select_follow='start hand following and take off', select_follow_body='start body following and take off',select_follow_demo='start 3D RViz following demo')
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
    if args.hub or args.hub_preview:
        print_control_guide(pair_model.classes_ if pair_model is not None else ())
        if args.hub_preview:
            print('Camera-only formation preview: no drone commands are sent. Menu is shown but does not switch modes; no arming step.')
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
    cam = CameraCapture(args.camera)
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
    try: follow_range = CameraRange.load()
    except (OSError,ValueError,TypeError) as error:
        print(f'Could not load camera calibration; using full-frame bounds: {error}')
        follow_range = CameraRange()
    calibration = None
    calibration_notice = ''
    preview_context = dict(session='camera-preview', epoch=0, mode='formations', phase='active', state='preview', armed=False)
    start = time.monotonic()
    prev_ms = -1
    last_action = 'none'
    steering=HandSteering() if args.snake_steering=='position' else PointingSteering()
    dashboard = None
    scene_preview = ScenePreview()
    practice = GesturePractice()
    follow_selection = FollowSelection()
    body_tracker = None
    body_error = False
    try:
        if args.hub and not args.camera_overlay:
            dashboard = HubDashboard()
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
                if calibration is not None and not calibration_allowed(hub_status):
                    calibration = None
                    calibration_notice = 'Calibration cancelled: remain at the grounded menu'
                if hub and hub_status is None: hub_input = HubInput(args.hold, args.cooldown)
                practice.guard(hub_status)
                follow_selection.guard(hub_status)
                control_status = follow_selection.status(hub_status) if follow_selection.active else hub_status
                recognition_status = practice.status if practice.active else control_status
                snake_control = args.snake_player or bool(recognition_status and recognition_status['mode'] == 'snake')
                follow_control = bool(hub_status and hub_status['mode'] == 'follow')
                body_control = follow_control and hub_status.get('follow_kind')=='body'
                timestamp_ms = max(int((now - start) * 1000), prev_ms + 1)
                prev_ms = timestamp_ms
                result = detector.detect_for_video(mp_image, timestamp_ms)
                tracking_point = hand_position(result.hand_landmarks)
                body_poses = []
                if body_control:
                    tracking_point = None
                    if body_tracker is None and not body_error:
                        try: body_tracker = BodyTracker()
                        except Exception as error:
                            body_error = True
                            calibration_notice = 'Body model unavailable: '+str(error)
                    if body_tracker is not None:
                        try: tracking_point, body_poses = body_tracker.detect(mp_image,timestamp_ms)
                        except (ValueError,RuntimeError) as error:
                            calibration_notice = 'Body tracking unavailable: '+str(error)
                    for pose in body_poses:
                        for a,b in ((11,12),(11,23),(12,24),(23,24)):
                            if min(pose[a].visibility,pose[b].visibility)>.6:
                                cv2.line(frame,(int(pose[a].x*frame.shape[1]),int(pose[a].y*frame.shape[0])),
                                         (int(pose[b].x*frame.shape[1]),int(pose[b].y*frame.shape[0])),(0,200,255),2)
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
                    hand_caption = ('Model: ' if snake_control or hub or args.hub_preview else 'Control: ' if pair_model is not None else '')+f'{label} {score:.2f}'
                    if follow_control:hand_caption='Hand detected'
                    if dashboard is None:
                        cv2.putText(frame, hand_caption,
                                    (max(0, int(wrist.x*width)-30), max(20, int(wrist.y*height))),
                                    cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 255), 1)
                if args.two_hands:
                    label = resolve_command([pose for pose, _ in predictions])
                    score = min((confidence for _, confidence in predictions), default=0.0)
                    global_command = global_pose([pose for pose, _ in predictions]) if hub or args.hub_preview else None
                    if global_command:
                        label = global_command
                    if (hub or args.hub_preview) and label in ('palm','fist'):label='uncertain'
                    if recognition_status and (recognition_status['mode']=='menu' or recognition_status.get('phase')=='choose_follow'):label=menu_pose(result.hand_landmarks,label)
                    formation_context = not hub or recognition_status and recognition_status['mode'] == 'formations'
                    if label not in {'palm','fist','menu','arm'} and formation_context and detects_wrist_point(result.hand_landmarks):
                        label,score = 'clock',1.
                    # Always inspect the joint pose for diagnostics. Command resolution
                    # still gives reserved controls priority via select_pair_command.
                    if (pair_model is not None and len(predictions) == 2
                            and (not hub or recognition_status and recognition_status['mode'] == 'formations')):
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
                snake_pointer = snake_pointer_kind(result.hand_landmarks) if snake_control else None
                if snake_control:
                    label = snake_pose(result.hand_landmarks,label,ignore_single_fist=True)
                # The same formation can have a one-hand and a two-hand pose.
                pose_description = label
                if (hub or args.hub_preview) and label=='uncertain' and len(predictions)==1 and predictions[0][0] in ('palm','fist'):
                    pose_description=predictions[0][0]+' (no command)'
                if label=='arm' and (hub or args.hub_preview):pose_description='two index fingers (no action)'
                if snake_pointer: pose_description = snake_pointer+' pointing (landmarks)'
                if follow_control:
                    pose_description=('hand tracking (any pose)' if tracking_point is not None else
                                      'two fists: end run' if label=='menu' else 'show ONE hand')
                if (prediction in GESTURES_BY_SHAPE and pair_score >= args.threshold
                        and label == GESTURES_BY_SHAPE[prediction]):
                    pose_description = prediction+' (two hands)'
                    score = pair_score
                source = len(predictions) if pair_model is not None and label in SHAPE_GESTURES else None
                if calibration is not None:
                    updated_range = calibration.update(tracking_point,tracking_point is not None,now)
                    if updated_range is not None:
                        try:
                            updated_range.save()
                            follow_range = updated_range
                            calibration_notice = 'Calibration saved. E to enable; choose 3 to start Follow.'
                        except OSError as error:
                            calibration_notice = f'Could not save calibration: {error}'
                        calibration = None
                pair_lines = None
                if pair_model is not None and (not hub or recognition_status and recognition_status['mode'] == 'formations'):
                    pair_lines = (pair_feedback(prediction, pair_score, label, args.threshold)
                                  if len(predictions) == 2 else
                                  (f'Two-hand pose: waiting for 2 hands ({len(predictions)} visible)',
                                   'A custom Heart pose uses BOTH hands together'))
                event = None if practice.active else ((hub_input.update(label, now, control_status, source=source) if control_status else None) if hub or args.hub_preview else gate.accept(label, now, source=source))
                if snake_control:
                    pointing = pointing_direction(result.hand_landmarks)
                    can_steer = enabled and not practice.active and label not in {'palm','fist','menu','arm'}
                    if args.snake_steering=='gesture': turn=steering.update(pointing,now,enabled=can_steer)
                    else: turn=steering.update(hand_x,hand_y,now,pointing=label=='one' and can_steer)
                    if turn and args.send and enabled and not practice.active:
                        if hub: hub.command(turn, now)
                        else: udp.sendto(turn.encode('ascii'),(args.host,args.port))
                        last_action='steer '+turn
                if dashboard or snake_control or follow_control or calibration is not None:
                    # Mirror interactive control displays; retain trained input coordinates.
                    frame=cv2.flip(frame,1)
                    h,w=frame.shape[:2]
                    if snake_control and args.snake_steering=='position':
                        cv2.rectangle(frame,(int(.32*w),int(.32*h)),(int(.68*w),int(.68*h)),(255,180,0),2)
                practice.update(label,now,source,pointing if snake_control else None)
                if follow_control and hub_status.get('follow_kind')!='demo' and enabled and not practice.active and tracking_point is not None:
                    try: follow_point = tracking_point if body_control else follow_range.map(tracking_point)
                    except (ValueError,TypeError): pass
                    else: hub.track(follow_point, now)
                if event=='select_follow' and not follow_selection.active and hub_status and hub_status['mode']=='menu':
                    if enabled and hub.pending is None and follow_selection.open(hub_status):
                        if dashboard is not None: dashboard.page='main'
                    event=None
                elif follow_selection.active and event is not None:
                    if event=='menu':
                        follow_selection.stop();event=None
                    elif event in ('select_follow','select_follow_body','select_follow_demo'):
                        if event=='select_follow_body' and not BODY_MODEL_PATH.is_file():
                            calibration_notice='Missing body model; select Hand instead.';event=None
                        elif enabled:
                            if event=='select_follow_body' and body_tracker is None:
                                try: body_tracker=BodyTracker()
                                except Exception as error:
                                    calibration_notice='Cannot start body model: '+str(error);event=None
                            if event is not None: follow_selection.stop()
                if event is not None:
                    last_action = f'{pose_description if event == label else event} -> {actions[event]}'
                    if args.send and enabled:
                        if hub: hub.command(event, now)
                        else: udp.sendto(event.encode('ascii'), (args.host, args.port))
                        print('SENT:', last_action)
                    else:
                        print('PREVIEW:', last_action)
                if dashboard is not None:
                    view_now=time.monotonic()
                    hub.tick(view_now)
                    latest_status=hub.status if hub.fresh(view_now) else None
                    follow_selection.guard(latest_status)
                    practice.guard(latest_status)
                    display_status=follow_selection.status(latest_status) if follow_selection.active else latest_status
                    display_status=scene_preview.present(display_status,view_now)
                    view = panel_state(display_status, enabled, hub_input, view_now, label=label,
                        hand_count=len(predictions), tracked=tracking_point is not None,
                        last_action=last_action, custom_labels=pair_model.classes_ if pair_model is not None else (),
                        calibration=calibration, notice=calibration_notice,
                        pending=hub.pending is not None, error=hub.error,
                        direction=pointing if snake_control else None, practice=practice)
                    render_camera(frame, view, hand_count=len(predictions),
                        camera_range=follow_range if (follow_control and not body_control and hub_status.get('follow_kind')!='demo') or calibration is not None else None,
                        tracking_point=tracking_point if (follow_control and hub_status.get('follow_kind')!='demo') or calibration is not None else None)
                    dashboard.show(view, frame, view_now)
                else:
                    status = 'SENDING ON' if args.send and enabled else 'PREVIEW ONLY'
                    confidence_text = 'position' if follow_control else 'geometry' if snake_pointer else f'{score:.2f}'
                    cv2.putText(frame, f'{status} | gesture: {pose_description} ({confidence_text})',
                                (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 240, 0), 2)
                    cv2.putText(frame, f'Last stable: {last_action}', (10, 60),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                    cv2.putText(frame, 'E: enable/disable UDP | X: land | Q: quit',
                                (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                    if snake_control:
                        snake_hint = ('Point INDEX or THUMB LEFT / RIGHT / UP / DOWN' if args.snake_steering=='gesture' else
                                      'Point one finger: move LEFT / RIGHT / UP / DOWN; center = straight')
                        cv2.putText(frame,snake_hint,
                                    (10,120),cv2.FONT_HERSHEY_SIMPLEX,.48,(255,210,80),1)
                        for text,x,y in (('UP',w//2-15,145),('DOWN',w//2-25,h-15),
                                         ('LEFT',15,h//2),('RIGHT',w-65,h//2)):
                            cv2.putText(frame,text,(x,y),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,210,80),2)
                        if args.snake_steering=='gesture':
                            cv2.putText(frame,'Pointing: '+(pointing.upper() if pointing else 'none / diagonal'),
                                (10,235),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,220,255),1)
                        end_hint = ('Palm / single fist: no command | Two fists: end / menu' if hub else
                                    'Single fist: keep heading | Palm: land')
                        cv2.putText(frame,end_hint,
                            (10,260),cv2.FONT_HERSHEY_SIMPLEX,.44,(0,220,255),1)
                    if args.two_hands and not hub:
                        hint = ('Trained two-hand formations | Palm = LAND' if pair_model is not None
                                else 'Two peace = MOON | Two OK = HELIX | Palm = LAND')
                        cv2.putText(frame, hint,
                                    (10, 120), cv2.FONT_HERSHEY_SIMPLEX, .5, (255, 210, 80), 1)
                    if hub or args.hub_preview:
                        hint = ('Connecting to hub...' if hub_status is None else
                                'MENU: 1 formations | 2 Snake | 3 follow' if hub_status['mode'] == 'menu' else
                                f'{hub_status["mode"].upper()} | {hub_status["state"]}')
                        cv2.putText(frame, hint, (10, 155), cv2.FONT_HERSHEY_SIMPLEX, .52, (255, 210, 80), 1)
                        hub_shortcuts = ('Choose 1 / 2 / 3 to START and TAKE OFF' if hub_status and hub_status['mode']=='menu' else
                                         'Two fists: END / MENU | Palm / single fist: no command')
                        cv2.putText(frame, hub_shortcuts,
                                    (10, 180), cv2.FONT_HERSHEY_SIMPLEX, .50, (255, 210, 80), 1)
                        message = 'Change pose to accept a new command; hands can stay visible' if hub_input.blocked else (hub_status or {}).get('message', '')
                        cv2.putText(frame, message[:95], (10, 205), cv2.FONT_HERSHEY_SIMPLEX, .44, (255, 255, 255), 1)
                    if pair_lines:
                        for index, line in enumerate(pair_lines):
                            cv2.putText(frame,line,(10,235+index*25),cv2.FONT_HERSHEY_SIMPLEX,.50,(0,220,255),1)
                    if follow_control or calibration is not None:
                        height,width=frame.shape[:2]
                        cv2.rectangle(frame,(int(follow_range.left*width),int(follow_range.top*height)),
                            (min(width-1,int(follow_range.right*width)),min(height-1,int(follow_range.bottom*height))),(255,190,40),2)
                        if tracking_point is not None:
                            cv2.circle(frame,(int(tracking_point[0]*width),int(tracking_point[1]*height)),7,(0,220,255),2)
                        lines = ([calibration.hint,calibration.error or ('Hold one hand steady...' if calibration.capturing else 'Position hand, then SPACE to capture; C cancels')]
                                 if calibration is not None else
                                 [follow_message(hub_status.get('follow')),
                                  follow_instruction(hub_status,enabled,len(predictions),tracking_point is not None,hub_status.get('follow_kind','hand')),
                                  'C: calibrate on ground | R: reset bounds'])
                        if calibration_notice and calibration is None: lines.append(calibration_notice)
                        for index,line in enumerate(lines):
                            cv2.putText(frame,line,(10,235+index*25),cv2.FONT_HERSHEY_SIMPLEX,.48,(0,220,255),1)
                    elif hub_status and hub_status['mode']=='menu':
                        for index,line in enumerate(['C: calibrate Follow | R: reset bounds',calibration_notice]):
                            if line:cv2.putText(frame,line,(10,235+index*25),cv2.FONT_HERSHEY_SIMPLEX,.48,(0,220,255),1)
                if dashboard is None: cv2.imshow(CAMERA_TITLE, frame)
                key = cv2.waitKey(1) & 0xFF
                if dashboard is not None: key = dashboard.key(key)
                if key in (ord('q'), ord('Q'), 27):
                    break
                if key in (ord('p'),ord('P')) and hub:
                    if practice.active:
                        practice.stop();hub_input=HubInput(args.hold,args.cooldown)
                    elif calibration is None and hub.pending is None and practice.start(hub_status):
                        enabled=False;hub.disable();follow_selection.stop()
                        hub_input=HubInput(args.hold,args.cooldown)
                        if dashboard is not None:dashboard.page='main'
                    else:calibration_notice='Practice needs the grounded menu and no pending command.'
                if practice.active and key in (ord('j'),ord('k'),ord('l')):
                    practice.choose({'j':'menu','k':'formations','l':'snake'}[chr(key)])
                if key in (ord('e'), ord('E')):
                    if practice.active:
                        print('Exit Practice with P before enabling gestures.')
                        continue
                    if calibration is not None:
                        print('Finish calibration or press C to cancel before enabling sending.')
                        continue
                    enabled = (not enabled) if args.send else False
                    gate = StableGestureGate(args.hold, args.cooldown, known=gate_labels)
                    hub_input = HubInput(args.hold, args.cooldown)
                    if hub: hub.disable()
                    steering=HandSteering() if args.snake_steering=='position' else PointingSteering()
                    print('UDP sending', 'enabled' if enabled else 'disabled')
                if key in (ord('c'),ord('C')) and args.hub and not practice.active:
                    if calibration is not None:
                        calibration = None
                        calibration_notice = 'Calibration cancelled; previous bounds retained. E to enable.'
                    elif calibration_allowed(hub_status):
                        enabled = False
                        hub.disable()
                        hub_input = HubInput(args.hold,args.cooldown)
                        calibration = CalibrationWizard()
                        calibration_notice = ''
                    else:
                        calibration_notice = 'Calibration needs the grounded menu'
                if key == ord(' ') and calibration is not None: calibration.capture()
                if key in (ord('r'),ord('R')) and args.hub and not practice.active and calibration is None and calibration_allowed(hub_status):
                    try:
                        reset_range = CameraRange()
                        reset_range.save()
                        follow_range = reset_range
                        enabled = False; hub.disable(); hub_input = HubInput(args.hold,args.cooldown)
                        calibration_notice = 'Full-frame bounds restored. E to enable.'
                    except OSError as error: calibration_notice = f'Could not reset calibration: {error}'
                if key in (ord('x'), ord('X')):
                    practice.stop();follow_selection.stop()
                    enabled = False
                    gate = StableGestureGate(args.hold, args.cooldown, known=gate_labels)
                    hub_input = HubInput(args.hold, args.cooldown)
                    if hub: hub.disable()
                    steering=HandSteering() if args.snake_steering=='position' else PointingSteering()
                    if args.send:
                        if hub: hub.command('land', now)
                        else: udp.sendto(b'palm', (args.host, args.port))
                        print('KEYBOARD X: sent controlled-landing request; transmission disabled')
                    else:
                        print('KEYBOARD X: preview-only, no network command sent')
    finally:
        if args.send:
            # A final best-effort landing request; UDP delivery is not guaranteed.
            if hub: hub.command('land', time.monotonic())
            else: udp.sendto(b'palm', (args.host, args.port))
        if body_tracker is not None: body_tracker.close()
        udp.close()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
