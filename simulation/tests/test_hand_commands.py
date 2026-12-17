"""Ambiguous pairs must not leak individual formation/takeoff commands."""
import unittest

from app.gesture_gate import StableGestureGate
from app.hand_commands import COMMANDS, SINGLE_POSES, resolve_command
from app.hand_commands import pair_feedback, select_pair_command
from simulation.controllers.gesture_bridge import parse_gesture


class HandCommandTests(unittest.TestCase):
    def test_pair_diagnostics_explain_confidence_and_reserved_control_priority(self):
        for builtin in ('palm','fist','menu','arm'):
            effective=select_pair_command(builtin,'heart',.99,{'heart','unknown'})
            joint,reason=pair_feedback('heart',.99,effective)
            self.assertIn('HEART',joint)
            self.assertIn('Control takes priority',reason)
            self.assertEqual(effective,builtin)
        joint,reason=pair_feedback('heart',.65,'uncertain')
        self.assertIn('65%',joint)
        self.assertIn('below 80%',reason)
        self.assertIn('Other pose',pair_feedback('unknown',.95,'uncertain')[1])

    def test_existing_single_hand_controls(self):
        for pose in SINGLE_POSES:
            self.assertEqual(resolve_command([pose]), pose)

    def test_pairs_and_receiver_protocol(self):
        for poses, command in ((['peace', 'peace'], 'moon'), (['ok', 'ok'], 'helix')):
            self.assertEqual(resolve_command(poses), command)
            self.assertEqual(parse_gesture(command.encode('ascii')), command)

    def test_ambiguous_pair_never_takes_off_or_selects_single_formation(self):
        for poses in (['one', 'one'], ['one', 'peace'], ['peace', 'ok'],
                      ['peace', 'uncertain'], ['invalid hand', 'ok']):
            self.assertEqual(resolve_command(poses), 'uncertain')
            self.assertEqual(resolve_command(reversed(poses)), 'uncertain')

    def test_land_priority_and_grid(self):
        for pose in (*SINGLE_POSES, 'uncertain'):
            self.assertEqual(resolve_command(['palm', pose]), 'palm')
            self.assertEqual(resolve_command([pose, 'palm']), 'palm')
        self.assertEqual(resolve_command(['fist', 'fist']), 'fist')

    def test_missing_hands(self):
        self.assertEqual(resolve_command([]), 'no hand')
        self.assertEqual(resolve_command(['uncertain']), 'uncertain')

    def test_pair_requires_hold_and_releases_after_loss(self):
        gate = StableGestureGate(.7, 0, known=COMMANDS)
        self.assertIsNone(gate.accept(resolve_command(['peace', 'peace']), 0))
        self.assertEqual(gate.accept(resolve_command(['peace', 'peace']), .8), 'moon')
        self.assertIsNone(gate.accept('moon', 2))
        self.assertIsNone(gate.accept(resolve_command(['peace', 'uncertain']), 3))
        self.assertIsNone(gate.accept('moon', 3.1))
        self.assertEqual(gate.accept('moon', 4), 'moon')

    def test_two_hands_showing_three_make_the_circle(self):
        self.assertEqual(resolve_command(['three', 'three']), 'circle')
        self.assertEqual(resolve_command(['three']), 'three')  # one hand stays the sine curve
        self.assertIn('circle', COMMANDS)
        gate = StableGestureGate(.7, 0, known=COMMANDS)
        self.assertIsNone(gate.accept('circle', 0))
        self.assertEqual(gate.accept('circle', .8), 'circle')
        from app.control_guide import formation_hints
        self.assertIn('Two THREE signs: CIRCLE', formation_hints())

    def test_default_gate_remains_single_hand(self):
        gate = StableGestureGate()
        self.assertIsNone(gate.accept('moon', 0))
        self.assertIsNone(gate.accept('moon', 2))
