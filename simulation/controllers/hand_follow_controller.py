"""One drone follows a bounded camera target; all others stay on the ground."""
from simulation.controllers.gesture_bridge import SimulationController
from simulation.core.static_shapes import DRONES, HOME


class HandFollowController(SimulationController):
    DRONE_NAMES = DRONES[:1]
    HOME_POINTS = HOME[:1]

    def __init__(self, swarm, grid_arrived=None):
        super().__init__(swarm, grid_arrived)
        self.send_command = None
        self.following = False

    def track(self, point, seq):
        self._track('target',point,seq)

    def track_3d(self,point,seq):
        self._track('target_3d',point,seq)

    def _track(self,action,point,seq):
        if self.state not in ('ready', 'following'): return
        self.send_command(dict(action=action, point=point, seq=seq))
        self.following = True
        self.state = 'following'
        # Force a measured grid return before landing, even if the hand was centered.
        self.current_goals = ()

    def _move(self, points, seconds):
        if points != self.home: return False
        self.by_name[self.drone_names[0]].goTo(list(points[0]), yaw=0., duration=seconds)
        self.current_goals = points
        return True

    def stop_following(self):
        if self.send_command: self.send_command(dict(action='stop'))
        self.following = False

    def handle(self, label, now=None):
        if label in ('palm', 'fist'): self.stop_following()
        if label == 'fist' and self.state == 'following': self.state = 'showing'
        if label in ('one', 'palm', 'fist'): super().handle(label, now)

    def land(self, reason='Land', now=None):
        self.stop_following()
        super().land(reason, now)

    def keyboard_command(self, command):
        print('FOLLOW: ground menu 3, then 1=Hand / 2=Body; two fists=end run/menu; X=land.', flush=True)
