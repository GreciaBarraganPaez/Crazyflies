"""Record, inspect, train and preview custom two-hand formation gestures.

Default command opens a small development menu. It never starts flight programs.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
from app.gesture_features import PAIR_FEATURE_COLUMNS, PAIR_NORMALIZATION
from app.control_guide import print_control_guide
from simulation.core.formation_registry import FORMATIONS

DATA = PROJECT_ROOT/'data'/'landmarks_two_hands'
CANDIDATE = PROJECT_ROOT/'models'/'candidates'/'gesture_svm_two_hands.joblib'
REPORTS = PROJECT_ROOT/'reports'/'two_hands_candidate'
ACTIVE = PROJECT_ROOT/'models'/'gesture_svm_two_hands.joblib'
MIN_SESSION_SAMPLES = 30


def audit_dataset(directory=DATA):
    counts = {label: Counter() for label in (*FORMATIONS, 'unknown')}
    errors = []
    for path in sorted(Path(directory).rglob('*.csv')):
        with path.open(newline='', encoding='utf-8') as stream:
            reader = csv.DictReader(stream)
            required = {'label','person_id','session_id',*PAIR_FEATURE_COLUMNS}
            if not required.issubset(reader.fieldnames or []):
                errors.append(f'{path}: incompatible two-hand CSV header'); continue
            for line, row in enumerate(reader, 2):
                try:
                    label, person, session = (row[key].strip() for key in ('label','person_id','session_id'))
                    if label not in counts or not person or not session: raise ValueError()
                    if not all(math.isfinite(float(row[key])) for key in PAIR_FEATURE_COLUMNS): raise ValueError()
                except (ValueError, TypeError, KeyError, AttributeError):
                    errors.append(f'{path}:{line}: invalid label, metadata or coordinates'); continue
                counts[label][person+':'+session] += 1
    return dict(labels={label:dict(samples=sum(sessions.values()), sessions=dict(sessions),
        ready=sum(n >= MIN_SESSION_SAMPLES for n in sessions.values()) >= 2)
        for label,sessions in counts.items()}, errors=errors)


def eligible_labels(audit):
    if audit['errors'] or not audit['labels']['unknown']['ready']: return []
    return [label for label in FORMATIONS if audit['labels'][label]['ready']]


def recording_next_steps(audit, formation):
    """Explain what the selected custom pose needs, not every optional label."""
    if audit['errors']:
        return ['Resolve the dataset errors before training. Existing controls remain available.']
    missing = []
    for label in (formation, 'unknown'):
        info = audit['labels'][label]
        sessions = sum(n >= MIN_SESSION_SAMPLES for n in info['sessions'].values())
        if sessions < 2:
            missing.append(f'{label}: {2-sessions} more independent session(s), with 30+ valid samples each')
    if missing:
        return [*missing, 'Use Record after a break/change of position. More frames in the same session do not count as another session.']
    return [f'{formation} + unknown are ready to train a candidate.',
            'Then preview the candidate, including palm, two fists and two index fingers, before enabling.']


def print_status(formation='heart'):
    audit = audit_dataset()
    print('\nTwo-hand dataset: samples / sessions with at least 30 valid samples')
    for label, info in audit['labels'].items():
        sessions = sum(n >= MIN_SESSION_SAMPLES for n in info['sessions'].values())
        state = 'ready' if info['ready'] else 'record more' if info['samples'] or label in (formation, 'unknown') else 'optional custom pose'
        print(f'  {label:8} {info["samples"]:4} samples | {sessions} sessions | '+state)
    for error in audit['errors'][:8]: print('  DATA ERROR: '+error)
    print('Ready to train: '+(', '.join(eligible_labels(audit)) or 'none'))
    print('Existing pending/unsupported formations remain outside this training set.')
    print(f'Next for custom {formation}:')
    for step in recording_next_steps(audit, formation): print('  '+step)
    print('Other formations can keep their existing controls; two-hand recordings are optional.')
    return audit


def train_candidate(formation):
    audit = print_status(formation); labels = eligible_labels(audit)
    if formation not in labels:
        raise ValueError(f'Record {formation} and unknown in at least two sessions, with 30+ samples per label/session.')
    print('Training a separate candidate; the active classifier stays in place.')
    command = [sys.executable, str(PROJECT_ROOT/'tools/gestures/train_model.py'),
        '--two-hands','--mirror-augment','--rotate-augment','--mode','session','--test-size','.5','--data',str(DATA),'--labels',*labels,'unknown',
        '--model',str(CANDIDATE),'--reports',str(REPORTS)]
    subprocess.run(command,cwd=PROJECT_ROOT,check=True)
    evaluation=json.loads((REPORTS/'evaluation.json').read_text(encoding='utf-8'))
    print(f'At the live confidence threshold: held-out accuracy {evaluation["live_accuracy"]:.1%}')
    for label in evaluation['labels']:
        print(f'  {label}: recall {evaluation["live_per_class"][label]["recall"]:.1%}')
    try: validate_candidate()
    except ValueError as error: print('Not ready to enable: '+str(error))
    print('Next: preview the candidate and test the global gestures and existing formation commands.')


def validate_candidate(candidate=CANDIDATE, report=REPORTS/'evaluation.json'):
    candidate, report = Path(candidate), Path(report)
    if not candidate.is_file() or not report.is_file(): raise ValueError('Train a candidate first.')
    evaluation = json.loads(report.read_text(encoding='utf-8'))
    if evaluation.get('model_sha256') != hashlib.sha256(candidate.read_bytes()).hexdigest():
        raise ValueError('Candidate and evaluation do not match. Train again.')
    if (evaluation.get('split') not in ('session','person') or
            not evaluation.get('train_sessions') or not evaluation.get('test_sessions') or
            set(evaluation['train_sessions']) & set(evaluation['test_sessions'])):
        raise ValueError('A separate-session/person evaluation is required.')
    labels = set(evaluation.get('labels', []))
    if 'unknown' not in labels or not labels-{'unknown'} or labels-{'unknown'}-set(FORMATIONS):
        raise ValueError('Candidate labels must be formations plus unknown.')
    if evaluation.get('live_threshold') != .8: raise ValueError('Evaluation must use the live 0.80 confidence threshold.')
    accuracy = evaluation.get('live_accuracy', 0)
    recalls = [evaluation.get('live_per_class',{}).get(label,{}).get('recall',0) for label in labels]
    if not accuracy >= .90 or not all(recall >= .80 for recall in recalls):
        raise ValueError('At the live 0.80 confidence threshold, the candidate needs 90% held-out accuracy and 80% recall per label. Record more varied examples and retrain.')
    import joblib
    artifact = joblib.load(candidate)
    if (artifact.get('normalization') != PAIR_NORMALIZATION or artifact.get('feature_columns') != PAIR_FEATURE_COLUMNS
            or set(artifact['model'].classes_) != labels):
        raise ValueError('Candidate features or labels do not match its evaluation.')
    return evaluation


def activate_candidate(candidate=CANDIDATE, report=REPORTS/'evaluation.json', active=ACTIVE):
    evaluation = validate_candidate(candidate,report)
    active, candidate = Path(active), Path(candidate)
    backup = None
    if active.exists():
        import joblib
        previous = joblib.load(active)
        previous_labels = set(previous['model'].classes_)-{'unknown'}
        if not previous_labels <= set(evaluation['labels']):
            raise ValueError('Candidate omits active custom formations. Record/evaluate those labels too before replacing the model.')
        backup = active.parent/'backups'/('two-hands-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.joblib')
        backup.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(active,backup)
    active.parent.mkdir(parents=True,exist_ok=True)
    temporary = active.with_suffix('.joblib.pending')
    try:
        shutil.copy2(candidate,temporary)
        temporary.replace(active)
    finally:
        if temporary.exists(): temporary.unlink()
    print('Enabled custom formations: '+', '.join(sorted(set(evaluation['labels'])-{'unknown'})))
    if backup: print('Previous model saved: '+str(backup))
    print('Restart only the webcam to load it. Global hub gestures remain reserved.')
    return backup


def run_action(action, args):
    if action == 'status': print_status(args.formation)
    elif action == 'controls': print_control_guide()
    elif action in ('record','record-unknown'):
        command = [sys.executable,str(PROJECT_ROOT/'tools/gestures/record_gestures.py'),
            '--guided','--label',args.formation,'--person',args.person,'--camera',str(args.camera)]
        if action=='record-unknown': command.append('--unknown-only')
        subprocess.run(command,cwd=PROJECT_ROOT,check=True)
        audit=print_status(args.formation)
        if args.formation not in eligible_labels(audit):
            print('Repeat recording after a break/change of position to collect another independent session.')
    elif action == 'train': train_candidate(args.formation)
    elif action in ('preview', 'preview-current'):
        if action == 'preview' and not CANDIDATE.is_file():
            raise ValueError('Train a candidate first, or choose Preview current controls to test without training.')
        print('Camera-only preview. No drone commands are sent. Remove hands briefly, then test poses.')
        command = [sys.executable,'-m','app.gesture_sender','--hub-preview','--camera',str(args.camera)]
        if action == 'preview': command.extend(['--pair-model',str(CANDIDATE)])
        else: print('Using the current live model(s); no candidate is loaded or enabled.')
        subprocess.run(command,cwd=PROJECT_ROOT,check=True)
    elif action == 'activate': activate_candidate()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',default='menu',choices=('menu','status','controls','record','record-unknown','train','preview','preview-current','activate'))
    parser.add_argument('--formation',default='heart',choices=tuple(FORMATIONS))
    parser.add_argument('--person',default='p01')
    parser.add_argument('--camera',type=int,default=0)
    args=parser.parse_args()
    if args.action != 'menu':
        try:run_action(args.action,args)
        except (ValueError,subprocess.CalledProcessError) as error:parser.exit(1,str(error)+'\n')
        return
    print('GESTURE LAB: land, then close the normal webcam with Q before recording/preview.')
    print('Begin with a two-hand heart. Complete two recording sessions with a break/change of position between them.')
    print_status(args.formation)
    while True:
        print(f'\n1 Record {args.formation} + unknown | 2 Dataset status | 3 Train candidate')
        print('4 Preview candidate | 5 Enable candidate | 6 Preview current controls | 7 Gesture map')
        print('8 Record other poses only | 0 Exit')
        try: choice=input('Choose: ').strip()
        except (EOFError,KeyboardInterrupt):break
        if choice=='0':break
        action={'1':'record','2':'status','3':'train','4':'preview','5':'activate','6':'preview-current','7':'controls','8':'record-unknown'}.get(choice)
        if action:
            try:run_action(action,args)
            except (ValueError,subprocess.CalledProcessError) as error:print(str(error))


if __name__=='__main__': main()
