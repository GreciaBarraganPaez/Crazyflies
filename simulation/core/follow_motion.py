"""Bounded camera-plane following with continuous position/velocity/acceleration."""
import math
from simulation.scenes.trajectories import segment
from simulation.core.blended_transitions import bezier_controls

STEP = .10
CRUISE_SPEED = .85
MAX_SPEED = 1.2
MAX_ACCEL = 1.3
MAX_JERK = 5.
BOUNDS = ((-4.5, 4.5), (-1.31, -1.29), (1.0, 5.6))


def camera_target(point):
    x, y = point
    if not all(math.isfinite(p) and 0 <= p <= 1 for p in point):
        raise ValueError('Invalid camera point')
    return (7.*(x-.5), -1.3, 4.8-3.*y)


def step(state, target, duration=STEP):
    """Jerk-limited acceleration; every native segment joins the previous p/v/a."""
    p, v, a = state
    next_a = []
    for axis in range(3):
        velocity = max(-CRUISE_SPEED, min(CRUISE_SPEED, 1.6*(target[axis]-p[axis])))
        desired = max(-MAX_ACCEL, min(MAX_ACCEL, 3.*(velocity-v[axis])))
        next_a.append(max(a[axis]-MAX_JERK*duration,
                          min(a[axis]+MAX_JERK*duration, desired)))
    next_v = tuple(v[i]+.5*(a[i]+next_a[i])*duration for i in range(3))
    next_p = tuple(p[i]+v[i]*duration+(a[i]/3+next_a[i]/6)*duration**2 for i in range(3))
    piece = segment(state, (next_p, next_v, tuple(next_a)), duration)
    controls = bezier_controls([piece])[0]
    velocity_controls = (controls[1:]-controls[:-1])*5/duration
    if abs(velocity_controls).max() > MAX_SPEED:
        raise ValueError('Follow trajectory would exceed the preview speed limit')
    if any(controls[:, axis].min() < low or controls[:, axis].max() > high
           for axis, (low, high) in enumerate(BOUNDS)):
        raise ValueError('Follow trajectory would leave the preview workspace')
    return piece
