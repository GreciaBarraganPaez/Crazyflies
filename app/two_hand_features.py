"""Stable paired-hand features for two-hand gesture models."""
from app.gesture_features import normalize_landmarks

PAIR_FEATURE_COLUMNS = tuple(
    f"hand{hand}_{axis}{index}"
    for hand in (1, 2)
    for index in range(21)
    for axis in ("x", "y", "z")
)


def normalize_pair(hands):
    """Return two normalized 63-value hand vectors in stable hand order."""
    if len(hands) < 2:
        raise ValueError("Two hands are required")
    normalized = [normalize_landmarks(hand) for hand in hands[:2]]
    return tuple(normalized)
