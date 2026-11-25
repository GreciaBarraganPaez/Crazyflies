"""One ideal-motion fleet for formations, playable Snake and hand following."""
import json
import rclpy
from std_msgs.msg import String
from rclpy.qos import QoSProfile, DurabilityPolicy
from simulation.servers.preview_server import ContinuousPreviewServer
from simulation.runtime.hub_snake import HubPlayerRuntime
from simulation.runtime.hand_follow import HandFollowRuntime


class HubServer(ContinuousPreviewServer):
    def __init__(self):
        self.snake = self.follow = self.hub = None
        super().__init__()
        self.declare_parameter('swarmgesture.hub', True)
        if not self.has_parameter('swarmgesture.hub_port'):
            self.declare_parameter('swarmgesture.hub_port', 5055)
        self.declare_parameter('swarmgesture.snake_player', True)
        self.scene_status = self.create_publisher(String, '/swarmgesture/snake_player/status',
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.snake = HubPlayerRuntime(self)
        self.follow = HandFollowRuntime(self)

    def scene_event(self, data):
        message = String(); message.data = json.dumps(data)
        self.scene_status.publish(message)

    def receive_scene(self, message):
        data = {}
        try:
            data = json.loads(message.data)
            if not isinstance(data, dict):
                raise ValueError('Expected scene command')
            self.snake.command(data)
        except (ValueError, TypeError, KeyError) as error:
            self.snake.emit('rejected', action=data.get('action') if isinstance(data, dict) else None, reason=str(error))

    def receive_follow(self, message):
        try:
            data = json.loads(message.data)
            if not isinstance(data, dict):
                raise ValueError('Expected follow command')
            self.follow.command(data)
        except (ValueError, TypeError, KeyError) as error:
            self.get_logger().warning('Rejected follow input: '+str(error))

    def _timer_callback(self):
        if self.snake: self.snake.update(self.backend.time())
        if self.follow: self.follow.update(self.backend.time())
        super()._timer_callback()
        if self.hub: self.hub.update()

    def _go_to_callback(self, request, response, name='all'):
        if self.follow and name in ('all', 'cf231'): self.follow.clear()
        return super()._go_to_callback(request, response, name)

    def _takeoff_callback(self, request, response, name='all'):
        if self.snake: self.snake.clear()
        if self.follow: self.follow.clear()
        return super()._takeoff_callback(request, response, name)

    def _land_callback(self, request, response, name='all'):
        if self.snake: self.snake.clear()
        if self.follow: self.follow.clear()
        return super()._land_callback(request, response, name)


def main():
    rclpy.init(); server = HubServer()
    print(f'Gesture hub simulator ready: 19 drones, ideal preview; use_sim_time={server.get_parameter("use_sim_time").value}.', flush=True)
    if server._ros_parameters['sim']['backend'] != 'none':
        raise RuntimeError('Gesture hub requires ideal preview')
    for cf in server.cfs.values():
        cf.setpoint.position.x, cf.setpoint.position.y, cf.setpoint.position.z = map(float, cf.initialPosition)
    from simulation.runtime.hub_app import HubApp
    try:
        server.hub = HubApp(server,port=server.get_parameter('swarmgesture.hub_port').value)
        rclpy.spin(server)
    except KeyboardInterrupt: pass
    finally:
        if server.hub: server.hub.close()
        server.on_shutdown_callback(); server.destroy_node(); rclpy.try_shutdown()


if __name__ == '__main__': main()
