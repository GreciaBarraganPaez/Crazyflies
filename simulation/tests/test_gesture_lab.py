"""Guided capture, independent-session readiness and reversible model activation."""
import csv
from collections import Counter
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import joblib
from app.gesture_features import PAIR_FEATURE_COLUMNS, PAIR_NORMALIZATION
from app.hand_commands import select_pair_command
from tools.gestures.capture_plan import CapturePlan
from tools.gestures.gesture_lab import PROJECT_ROOT, audit_dataset, eligible_labels, activate_candidate, validate_candidate


class CaptureTests(unittest.TestCase):
    def test_countdown_tracking_loss_and_interval(self):
        plan=CapturePlan();plan.toggle(0)
        self.assertIsNone(plan.accept(2.9,True))
        self.assertIsNone(plan.accept(3.,False))
        self.assertEqual(plan.accept(3.,True),'heart')
        self.assertIsNone(plan.accept(3.1,True))
        self.assertEqual(plan.accept(3.5,True),'heart')
        plan.toggle(4);self.assertIsNone(plan.accept(8,True))
        plan.toggle(9);self.assertIsNone(plan.accept(11,True))

    def test_complete_session_has_targets_and_reserved_negative_examples(self):
        plan=CapturePlan();labels=[];now=0
        self.assertFalse(plan.advance())
        while not plan.done:
            plan.toggle(now); now+=3
            for _ in range(30):
                labels.append(plan.accept(now,True));now+=.5
            self.assertTrue(plan.complete);self.assertFalse(plan.recording)
            self.assertIsNone(plan.accept(now+1,True))
            self.assertTrue(plan.advance());now+=4
        self.assertEqual(Counter(labels),Counter(heart=60,unknown=90))
        self.assertFalse(plan.advance())


class PartialModelTests(unittest.TestCase):
    def test_heart_candidate_preserves_untrained_builtin_formations(self):
        for command in ('moon','helix'):
            self.assertEqual(select_pair_command(command,'unknown',.99,{'heart','unknown'}),command)
        self.assertEqual(select_pair_command('moon','heart',.95,{'heart','unknown'}),'peace')

    def test_uncertain_or_unknown_never_invents_a_custom_command(self):
        self.assertEqual(select_pair_command('uncertain','heart',.7,{'heart','unknown'}),'uncertain')
        self.assertEqual(select_pair_command('moon','unknown',.99,{'moon','unknown'}),'uncertain')
        self.assertEqual(select_pair_command('uncertain',None,0,{'heart','unknown'}),'uncertain')

    def test_global_gestures_win_over_classifier_even_at_full_confidence(self):
        for command in ('palm','fist','menu','arm'):
            self.assertEqual(select_pair_command(command,'heart',1.,{'heart','unknown'}),command)


def write_samples(root,label,session,n=30,value=0.):
    path=Path(root)/(label+'.csv')
    new=not path.exists()
    with path.open('a',newline='',encoding='utf-8') as stream:
        columns=['label','person_id','session_id',*PAIR_FEATURE_COLUMNS]
        writer=csv.DictWriter(stream,fieldnames=columns)
        if new: writer.writeheader()
        for _ in range(n):
            writer.writerow(dict(label=label,person_id='p01',session_id=session,
                                 **{key:value for key in PAIR_FEATURE_COLUMNS}))


class ReadinessTests(unittest.TestCase):
    def test_many_frames_in_one_session_are_not_independent_sessions(self):
        with TemporaryDirectory() as tmp:
            write_samples(tmp,'heart','a',100)
            write_samples(tmp,'unknown','a',100)
            self.assertEqual(eligible_labels(audit_dataset(tmp)),[])
            write_samples(tmp,'heart','b');write_samples(tmp,'unknown','b')
            write_samples(tmp,'moon','old',72)
            self.assertEqual(eligible_labels(audit_dataset(tmp)),['heart'])

    def test_invalid_schema_blocks_training_without_modifying_file(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'heart.csv';path.write_text('label,x0\nheart,0\n')
            before=path.read_bytes();audit=audit_dataset(tmp)
            self.assertTrue(audit['errors']);self.assertEqual(eligible_labels(audit),[])
            self.assertEqual(path.read_bytes(),before)


def make_candidate(root,labels=('heart','unknown')):
    root=Path(root);model=root/'candidate.joblib';report=root/'evaluation.json'
    joblib.dump(dict(model=SimpleNamespace(classes_=labels),feature_columns=PAIR_FEATURE_COLUMNS,
                     normalization=PAIR_NORMALIZATION),model)
    data=dict(model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),split='session',
              labels=list(labels),train_sessions=['p01:a'],test_sessions=['p01:b'],
              live_threshold=.8,live_accuracy=.98,live_per_class={label:dict(recall=.95) for label in labels})
    report.write_text(json.dumps(data))
    return model,report


class ActivationTests(unittest.TestCase):
    def test_candidate_activation_preserves_a_previous_model_backup(self):
        with TemporaryDirectory() as tmp:
            candidate,report=make_candidate(tmp);active=Path(tmp)/'active.joblib'
            joblib.dump(dict(model=SimpleNamespace(classes_=['heart','unknown'])),active)
            before=active.read_bytes()
            with patch('builtins.print'):
                backup=activate_candidate(candidate,report,active)
            self.assertEqual(backup.read_bytes(),before)
            self.assertEqual(active.read_bytes(),candidate.read_bytes())

    def test_replacing_a_model_cannot_drop_an_existing_custom_formation(self):
        with TemporaryDirectory() as tmp:
            candidate,report=make_candidate(tmp);active=Path(tmp)/'active.joblib'
            joblib.dump(dict(model=SimpleNamespace(classes_=['moon','unknown'])),active)
            before=active.read_bytes()
            with self.assertRaises(ValueError):activate_candidate(candidate,report,active)
            self.assertEqual(active.read_bytes(),before)

    def test_tampered_candidate_or_random_split_cannot_be_activated(self):
        with TemporaryDirectory() as tmp:
            candidate,report=make_candidate(tmp)
            candidate.write_bytes(candidate.read_bytes()+b'changed')
            with self.assertRaises(ValueError):validate_candidate(candidate,report)
            candidate,report=make_candidate(tmp)
            data=json.loads(report.read_text());data['split']='random';report.write_text(json.dumps(data))
            with self.assertRaises(ValueError):validate_candidate(candidate,report)

    def test_low_live_confidence_recall_blocks_activation(self):
        with TemporaryDirectory() as tmp:
            candidate,report=make_candidate(tmp)
            data=json.loads(report.read_text());data['live_per_class']['heart']['recall']=.4
            report.write_text(json.dumps(data))
            with self.assertRaises(ValueError):validate_candidate(candidate,report)


class TrainingPipelineTests(unittest.TestCase):
    def test_toy_candidate_pipeline_uses_session_holdout_and_excludes_unready_label(self):
        # Synthetic vectors check file/split/probability plumbing, not hand accuracy.
        with TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/'data';data.mkdir()
            for session in ('a','b'):
                write_samples(data,'heart',session,value=2.)
                write_samples(data,'unknown',session,value=-2.)
            for session in ('c','d'):
                write_samples(data,'sine',session,value=0.)
                write_samples(data,'unknown',session,value=-2.)
            write_samples(data,'moon','old',n=8,value=0.)
            candidate=root/'candidate.joblib';reports=root/'reports'
            result=subprocess.run([sys.executable,str(PROJECT_ROOT/'tools/gestures/train_model.py'),
                '--two-hands','--mode','session','--test-size','.5','--data',str(data),'--labels','heart','sine','unknown',
                '--model',str(candidate),'--reports',str(reports)],capture_output=True,text=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            evaluation=validate_candidate(candidate,reports/'evaluation.json')
            self.assertEqual(set(evaluation['labels']),{'heart','sine','unknown'})
            self.assertFalse(set(evaluation['train_sessions']) & set(evaluation['test_sessions']))
