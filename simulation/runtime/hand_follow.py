"""Native finite hand-follow segments; lost input decelerates into a hover."""
import time
import math
import cffirmware as firm
from crazyflie_sim.crazyflie_sil import TrajectoryPolynomialPiece
from simulation.core.follow_motion import STEP, camera_target, spatial_target, step, BOUNDS, SPATIAL_BOUNDS
from simulation.core.follow_status import TRACKING_TIMEOUT, tracking_state


class HandFollowRuntime:
    def __init__(self, server):
        self.server = server
        self.active = False
        self.target = None
        self.last_input = -float('inf')
        self.due = 0.
        self.sequence = -1
        self.speed = 0.
        self.spatial = False

    def clear(self):
        self.active = False
        self.target = None
        self.sequence = -1
        self.speed = 0.

    def status(self):
        age=max(0.,time.monotonic()-self.last_input) if self.active else None
        return dict(state=tracking_state(self.active,age,self.speed),
                    age=round(age,2) if age is not None else None, speed=round(self.speed,3))

    def command(self, data):
        if data.get('action') == 'stop':
            self.clear()
            return
        if data.get('action') not in ('target','target_3d'):
            raise ValueError('Unknown follow action')
        seq = data['seq']
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= self.sequence:
            return
        spatial=data['action']=='target_3d'
        target = spatial_target(data['point']) if spatial else camera_target(data['point'])
        # Only the active controller can send targets after takeoff.
        self.sequence = seq
        self.target = target
        self.last_input = time.monotonic()
        self.active = True
        self.spatial = spatial

    def update(self, now):
        if not self.active or now+1e-8 < self.due:
            return
        cf = self.server.cfs['cf231']
        ev = firm.plan_current_goal(cf.planner, now)
        state = tuple(tuple(getattr(v, k) for k in ('x', 'y', 'z'))
                      for v in (ev.pos, ev.vel, ev.acc))
        self.speed = math.sqrt(sum(v*v for v in state[1]))
        target = self.target if time.monotonic()-self.last_input < TRACKING_TIMEOUT else state[0]
        try:
            # Replan before the finite native trajectory ends. At its exact end
            # firmware enters a stopped state, which would reset v/a every tick.
            piece = step(state, target, duration=3*STEP,bounds=SPATIAL_BOUNDS if self.spatial else BOUNDS)
        except ValueError as error:
            self.server.get_logger().error(str(error))
            self.clear()
            return
        trajectory_id = 120
        if trajectory_id not in cf.trajectories:
            cf.uploadTrajectory(trajectory_id, 0, [TrajectoryPolynomialPiece(*piece.axes, (0.,)*8, piece.duration)])
        else:
            native = firm.piecewise_get(cf.trajectories[trajectory_id], 0)
            native.duration = piece.duration
            for axis, coefficients in enumerate((*piece.axes, (0.,)*8)):
                for j, value in enumerate(coefficients):
                    firm.poly4d_set(native, axis, j, value)
        trajectory = cf.trajectories[trajectory_id]
        trajectory.t_begin = now
        trajectory.timescale = 1.
        firm.plan_start_trajectory(cf.planner, trajectory, False, False, cf.cmdHl_pos)
        self.due = now+STEP
