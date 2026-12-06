"""Augmented features must match transforming real landmarks then normalizing."""
import math
from types import SimpleNamespace
import unittest
import numpy as np
from app.gesture_features import normalize_landmarks, normalize_hand_pair
from tools.gestures.augmentation import transform_features, augment_training


def hands():
    rng = np.random.default_rng(42)
    result = []
    for wrist, scale in (((.2, .4), .08), ((.7, .55), .14)):
        points = rng.normal(size=(21, 3)) * scale
        points[0] = 0
        points[9] = (scale, scale, .01)
        points[:, :2] += wrist
        result.append([SimpleNamespace(x=x, y=y, z=z) for x,y,z in points])
    return result


def transformed(hands, degrees, mirror):
    angle = math.radians(degrees); c, s = math.cos(angle), math.sin(angle)
    result = []
    for hand in hands:
        pose = []
        for point in hand:
            x = (1-point.x if mirror else point.x) - .5
            y = point.y - .5
            pose.append(SimpleNamespace(x=c*x-s*y+.5, y=s*x+c*y+.5, z=point.z))
        result.append(pose)
    return result


class AugmentationTests(unittest.TestCase):
    def test_pair_transforms_match_landmark_geometry_including_reordering(self):
        raw = hands(); original = normalize_hand_pair(raw)[None, :]
        before = original.copy()
        for angle in (0., -30., -15., 15., 30., 130.):
            for mirror in (False, True):
                with self.subTest(angle=angle, mirror=mirror):
                    expected = normalize_hand_pair(transformed(raw, angle, mirror))
                    np.testing.assert_allclose(transform_features(original, angle, mirror)[0], expected, atol=2e-6)
        np.testing.assert_array_equal(original, before)

    def test_mirror_swaps_hands_and_inverts_relative_scale_and_is_reversible(self):
        original = normalize_hand_pair(hands())[None, :]
        mirrored = transform_features(original, mirror=True)
        self.assertAlmostEqual(float(mirrored[0,-1]), 1/float(original[0,-1]), places=5)
        self.assertGreaterEqual(mirrored[0,-3], 0)
        np.testing.assert_allclose(transform_features(mirrored, mirror=True), original, atol=1e-6)

    def test_single_hand_matches_landmark_transform(self):
        raw = hands()
        expected = normalize_landmarks(transformed(raw, 30., True)[0])
        np.testing.assert_allclose(transform_features(normalize_landmarks(raw[0])[None,:],30.,True)[0],expected,atol=2e-6)

    def test_augmentation_keeps_originals_and_labels_and_rejects_other_schema(self):
        original = normalize_hand_pair(hands())[None,:]
        X,y = augment_training(original,np.array(['heart']),mirror=True,rotate=True)
        self.assertEqual(X.shape,(10,129));self.assertEqual(list(y),['heart']*10)
        np.testing.assert_array_equal(X[0],original[0])
        with self.assertRaises(ValueError): transform_features(np.zeros((1,126)))
