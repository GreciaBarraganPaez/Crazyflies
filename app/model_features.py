"""Keep the 63-, 126- and 129-feature model formats explicit and separate."""
import numpy as np
from app.gesture_features import FEATURE_COLUMNS, normalize_landmarks
from app.two_hand_features import PAIR_FEATURE_COLUMNS as UNIFIED_COLUMNS, normalize_hands_for_model


class LandmarkModelFeatures:
    def __init__(self, columns):
        self.columns = tuple(columns)
        if self.columns not in (tuple(FEATURE_COLUMNS), tuple(UNIFIED_COLUMNS)):
            raise ValueError('Expected a 63-feature single-hand or 126-feature unified classifier')
        self.unified = self.columns == tuple(UNIFIED_COLUMNS)

    def encode(self, hands):
        if not 1 <= len(hands) <= 2: raise ValueError('One or two hands are required')
        if self.unified: return normalize_hands_for_model(hands,normalize_landmarks)
        return normalize_landmarks(hands[0])

    def verify(self, model):
        model.predict_proba(np.zeros((1,len(self.columns)),dtype=np.float32))
