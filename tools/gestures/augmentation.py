"""Image-plane transforms for normalized 63-feature and joint 129-feature poses.

Transform training partitions only. Two-hand features must be reordered after
reflection/rotation to retain normalize_hand_pair's left-to-right convention.
"""
import numpy as np

ROTATION_DEGREES = (-30., -15., 15., 30.)


def transform_features(features, degrees=0., mirror=False):
    result = np.asarray(features, dtype=np.float32).copy()
    if result.ndim != 2 or result.shape[1] not in (63, 129):
        raise ValueError('Expected normalized 63-feature or joint 129-feature rows')
    if not np.all(np.isfinite(result)) or not np.isfinite(degrees):
        raise ValueError('Features and angle must be finite')
    paired = result.shape[1] == 129
    count = 2 if paired else 1
    angle = np.deg2rad(degrees)
    matrix = np.array([[np.cos(angle), -np.sin(angle)],
                       [np.sin(angle), np.cos(angle)]], dtype=np.float32)
    if mirror: matrix[:, 0] *= -1
    poses = result[:, :63*count].reshape(-1, count, 21, 3)
    poses[..., :2] = poses[..., :2] @ matrix.T
    if paired:
        if np.any(result[:, 128] <= 0): raise ValueError('Palm scale ratio must be positive')
        result[:, 126:128] = result[:, 126:128] @ matrix.T
        delta = result[:, 126:128]
        swap = (delta[:, 0] < 0) | ((delta[:, 0] == 0) & (delta[:, 1] < 0))
        # If both wrists coincide, the normalizer breaks ties by pose values.
        for i in np.flatnonzero(np.all(delta == 0, axis=1)):
            swap[i] = tuple(poses[i, 1].ravel()) < tuple(poses[i, 0].ravel())
        poses[swap] = poses[swap, ::-1].copy()
        result[swap, 126:128] *= -1
        result[swap, 128] = 1. / result[swap, 128]
    return result


def augment_training(features, labels, *, mirror=False, rotate=False, rotation_degrees=ROTATION_DEGREES):
    angles = (0., *rotation_degrees) if rotate else (0.,)
    copies = [(transform_features(features, angle, reflected), labels)
              for reflected in ((False, True) if mirror else (False,))
              for angle in angles]
    return np.concatenate([x for x, _ in copies]), np.concatenate([y for _, y in copies])
