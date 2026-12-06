"""Pose-independent camera target from one tracked hand's palm landmarks."""
import math


def hand_position(hands):
    # With two hands, pause tracking rather than jump between detection order;
    # the separate two-fist global command can still end the run.
    if len(hands)!=1 or len(hands[0])!=21:return None
    try:
        palm=[(float(hands[0][i].x),float(hands[0][i].y)) for i in (0,5,9,13,17)]
        if not all(math.isfinite(v) for point in palm for v in point):return None
        x=1-sum(point[0] for point in palm)/len(palm)
        y=sum(point[1] for point in palm)/len(palm)
        return tuple(max(0.,min(1.,v)) for v in (x,y))
    except (ValueError,TypeError,AttributeError):return None
