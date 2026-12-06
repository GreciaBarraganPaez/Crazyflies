"""Captured samples survive dataset rewrites and can be published repeatedly."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from tools.gestures.recording_store import RecordingStore, atomic_csv, read_rows
from tools.gestures.train_model import heldout_sessions


class RecordingStoreTests(unittest.TestCase):
    def test_journal_restores_baseline_and_new_samples_after_target_is_overwritten(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); target=root/'dataset'/'heart.csv';columns=['label','sample']
            original=[dict(label='heart',sample='old')]
            atomic_csv(target,columns,original)
            store=RecordingStore({'heart':target},columns,root/'local')
            for i in range(60):store.append(dict(label='heart',sample=str(i)))
            # Simulate the shared dataset being replaced during recording.
            other=dict(label='heart',sample='concurrent')
            atomic_csv(target,columns,[other])
            self.assertEqual(len(read_rows(store.path,columns)),60)
            store.publish(Counter(heart=60))
            self.assertEqual(len(read_rows(target,columns)),62)
            self.assertIn(original[0],read_rows(target,columns))
            self.assertIn(other,read_rows(target,columns))
            store.publish(Counter(heart=60))
            self.assertEqual(len(read_rows(target,columns)),62)

    def test_incomplete_journal_does_not_replace_existing_dataset(self):
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/'heart.csv';columns=['label','sample']
            atomic_csv(target,columns,[dict(label='heart',sample='old')])
            before=target.read_bytes()
            store=RecordingStore({'heart':target},columns,Path(tmp)/'local')
            store.append(dict(label='heart',sample='new'))
            with self.assertRaisesRegex(RuntimeError,'Local recording count mismatch'):
                store.publish(Counter(heart=2))
            self.assertEqual(target.read_bytes(),before)
            self.assertTrue(store.path.is_file())

    def test_fixed_session_holdout_is_the_same_for_all_training_variants(self):
        labels=np.array(['heart','unknown']*3)
        groups=np.array(['p:a']*2+['p:b']*2+['p:c']*2)
        train,test=heldout_sessions(labels,groups,['p:c'])
        self.assertEqual(list(train),[0,1,2,3]);self.assertEqual(list(test),[4,5])
        with self.assertRaises(ValueError):heldout_sessions(labels,groups,['missing'])
        with self.assertRaises(ValueError):heldout_sessions(labels,groups,['p:a','p:b','p:c'])
