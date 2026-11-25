"""High-level adapter hosted inside its own preview server; never a radio client."""
from types import SimpleNamespace
from simulation.core.static_shapes import DRONES


class PreviewDrone:
    def __init__(self, fleet, name): self.fleet, self.name = fleet, name
    def takeoff(self, targetHeight, duration): self.fleet.height('takeoff', targetHeight, duration, self.name)
    def land(self, targetHeight, duration): self.fleet.height('land', targetHeight, duration, self.name)

    def goTo(self, goal, yaw, duration):
        from crazyflie_interfaces.srv import GoTo
        request = GoTo.Request()
        request.goal.x, request.goal.y, request.goal.z = map(float, goal)
        request.yaw = float(yaw); request.duration = self.fleet.duration(duration)
        self.fleet.server._go_to_callback(request, GoTo.Response(), self.name)

    def uploadTrajectory(self, trajectory_id, offset, trajectory):
        from crazyflie_interfaces.srv import UploadTrajectory
        from crazyflie_interfaces.msg import TrajectoryPolynomialPiece
        request = UploadTrajectory.Request()
        request.trajectory_id = trajectory_id; request.piece_offset = offset
        for polynomial in trajectory.polynomials:
            piece = TrajectoryPolynomialPiece(); piece.duration = self.fleet.duration(polynomial.duration)
            piece.poly_x = polynomial.px.p.tolist(); piece.poly_y = polynomial.py.p.tolist()
            piece.poly_z = polynomial.pz.p.tolist(); piece.poly_yaw = polynomial.pyaw.p.tolist()
            request.pieces.append(piece)
        self.fleet.server._upload_trajectory_callback(request, UploadTrajectory.Response(), self.name)


class PreviewFleet:
    def __init__(self, server):
        self.server = server
        self.crazyfliesByName = {name: PreviewDrone(self, name) for name in DRONES}
        self.crazyflies = list(self.crazyfliesByName.values())

    def __getattr__(self, name): return getattr(self.server, name)

    @staticmethod
    def duration(seconds):
        from rclpy.duration import Duration
        return Duration(seconds=float(seconds)).to_msg()

    def height(self, action, height, seconds, name='all'):
        from crazyflie_interfaces import srv
        kind = srv.Takeoff if action == 'takeoff' else srv.Land
        request = kind.Request(); request.height = float(height); request.duration = self.duration(seconds)
        callback = self.server._takeoff_callback if action == 'takeoff' else self.server._land_callback
        callback(request, kind.Response(), name)

    def takeoff(self, targetHeight, duration): self.height('takeoff', targetHeight, duration)
    def land(self, targetHeight, duration): self.height('land', targetHeight, duration)

    def startTrajectory(self, trajectory_id, relative=False):
        from crazyflie_interfaces.srv import StartTrajectory
        request = StartTrajectory.Request()
        request.trajectory_id = trajectory_id; request.relative = relative; request.timescale = 1.
        self.server._start_trajectory_callback(request, StartTrajectory.Response())


def create_swarm(server):
    return SimpleNamespace(allcfs=PreviewFleet(server), timeHelper=SimpleNamespace(time=server.backend.time))
