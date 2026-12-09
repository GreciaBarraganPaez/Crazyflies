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
SPATIAL_BOUNDS = ((-4.5,4.5),(-4.5,4.5),(1.0,5.6))


def camera_target(point):
    x, y = point
    if not all(math.isfinite(p) and 0 <= p <= 1 for p in point):
        raise ValueError('Invalid camera point')
    return (7.*(x-.5), -1.3, 4.8-3.*y)


def spatial_target(point):
    if len(point)!=3 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)
                           for v in point):raise ValueError('Expected finite metric XYZ target')
    if any(not low<=v<=high for v,(low,high) in zip(point,((-3.5,3.5),(-3.5,1.5),(1.8,4.8)))):
        raise ValueError('3D follow target is outside the demo workspace')
    return tuple(point)


def step(state, target, duration=STEP, bounds=BOUNDS):
    """Jerk-limited acceleration; every native segment joins the previous p/v/a."""
    p, v, a = state
    if bounds==SPATIAL_BOUNDS:
        def limit(vector,maximum):
            length=math.sqrt(sum(x*x for x in vector))
            return tuple(x*min(1.,maximum/length) for x in vector) if length else tuple(vector)
        velocity=limit(tuple(1.6*(q-x) for q,x in zip(target,p)),CRUISE_SPEED)
        desired=limit(tuple(3.*(q-x) for q,x in zip(velocity,v)),MAX_ACCEL)
        delta=limit(tuple(q-x for q,x in zip(desired,a)),MAX_JERK*duration)
        next_a=tuple(x+q for x,q in zip(a,delta))
    else:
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
    speed_bound=max(math.sqrt(sum(v*v for v in vector)) for vector in velocity_controls) if bounds==SPATIAL_BOUNDS else abs(velocity_controls).max()
    if speed_bound > MAX_SPEED:
        raise ValueError('Follow trajectory would exceed the preview speed limit')
    if any(controls[:, axis].min() < low or controls[:, axis].max() > high
           for axis, (low, high) in enumerate(bounds)):
        raise ValueError('Follow trajectory would leave the preview workspace')
    return piece
