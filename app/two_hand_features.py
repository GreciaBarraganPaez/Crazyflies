"""Stable paired-hand features for two-hand gesture models."""
import numpy as np

from app.gesture_features import normalize_landmarks

PAIR_FEATURE_COLUMNS = tuple(
    f"hand_{hand}_{axis}{index}"
    for hand in ("a", "b")
    for index in range(21)
    for axis in ("x", "y", "z")
)


def normalize_hands_for_model(hands, normalize_one_hand):
    """Return one fixed 126-feature vector for one or two detected hands."""
    first = normalize_one_hand(hands[0])
    if len(hands) < 2:
        second = np.zeros_like(first)
    else:
        second = normalize_one_hand(hands[1])
    return np.concatenate((first, second)).astype(np.float32)


def normalize_pair(hands):
    """Return two normalized 63-value hand vectors in stable hand order."""
    if len(hands) < 2:
        raise ValueError("Two hands are required")
    normalized = [normalize_landmarks(hand) for hand in hands[:2]]
    return tuple(normalized)
