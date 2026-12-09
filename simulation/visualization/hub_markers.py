"""One latched MarkerArray follows the hub's mode and Snake roles."""
import json
import rclpy
from std_msgs.msg import String
from geometry_msgs.msg import Point
from visualization_msgs.msg import Marker
from rclpy.qos import QoSProfile, DurabilityPolicy
from rclpy.clock import Clock
from rclpy.clock_type import ClockType
from simulation.visualization.drone_markers import DroneMarkers
from simulation.visualization.snake_markers import COLORS
from simulation.scenes.play_snake import WIDTH, HEIGHT, CELL, BASE_Z
from simulation.core.follow_status import follow_message


class HubMarkers(DroneMarkers):
    def __init__(self):
        self.mode = 'menu'
        self.caption = 'GESTURE MENU: 1 formations | 2 Snake | 3 follow'
        self.roles = ('parked',)*8
        self.head = None
        self.follow = {}
        self.follow_kind = 'hand'
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        super().__init__(marker_qos=qos)
        self.destroy_timer(self.timer)
        self.timer = self.create_timer(.05, self.publish_markers, clock=Clock(clock_type=ClockType.STEADY_TIME))
        self.hub_subscription = self.create_subscription(String, '/swarmgesture/hub/status', self.receive_hub, qos)
        self.snake_subscription = self.create_subscription(String, '/swarmgesture/snake_player/status', self.receive_snake, qos)
        self.publish_markers()

    def receive_hub(self, message):
        try: data = json.loads(message.data)
        except (ValueError, TypeError): return
        if not isinstance(data, dict): return
        self.mode = data.get('mode', 'menu')
        self.caption = f'{self.mode.upper()} | {data.get("state", "")} | {data.get("message", "")}'
        self.follow = data.get('follow') if isinstance(data.get('follow'),dict) else {}
        self.follow_kind=data.get('follow_kind','hand')
        if self.mode=='follow': self.caption += ' | '+follow_message(self.follow,self.follow_kind)

    def receive_snake(self, message):
        try: data = json.loads(message.data)
        except (ValueError, TypeError): return
        if not isinstance(data, dict): return
        roles = data.get('roles', [])
        if len(roles) == 8 and all(role in COLORS for role in roles): self.roles = tuple(roles)
        self.head = data.get('head_id')

    def make_marker(self, name, index, color, kind):
        if self.mode == 'snake': color = COLORS[self.roles[index]] if index < 8 else (.13, .18, .22)
        elif self.mode == 'follow':
            active_color = {'tracking':(.15,1.,.4),'braking':(1.,.55,.08),'hover':(.2,.65,1.)}.get(self.follow.get('state'),(1.,.7,.08))
            color = active_color if index == 0 else (.13, .18, .22)
        return super().make_marker(name, index, color, kind)

    def decorate_markers(self, array):
        caption = Marker(); caption.header.frame_id = 'world'; caption.ns = 'hub'; caption.id = 0
        caption.type = Marker.TEXT_VIEW_FACING; caption.action = Marker.ADD
        caption.pose.orientation.w = 1.; caption.pose.position.z = .7; caption.scale.z = .24
        caption.color.r = caption.color.g = caption.color.b = caption.color.a = 1.
        caption.text = self.caption
        array.markers.append(caption)
        grid = Marker(); grid.header.frame_id = 'world'; grid.ns = 'hub'; grid.id = 1
        grid.type = Marker.LINE_LIST; grid.pose.orientation.w = 1.
        grid.action = Marker.ADD if self.mode == 'snake' else Marker.DELETE
        grid.scale.x = .018; grid.color.r = .15; grid.color.g = .4; grid.color.b = .6; grid.color.a = .8
        left, right = -WIDTH*CELL/2, WIDTH*CELL/2
        bottom, top = BASE_Z-CELL/2, BASE_Z+(HEIGHT-.5)*CELL
        for i in range(WIDTH+1):
            x = left+i*CELL
            grid.points.extend((Point(x=x, y=.06, z=bottom), Point(x=x, y=.06, z=top)))
        for j in range(HEIGHT+1):
            z = bottom+j*CELL
            grid.points.extend((Point(x=left, y=.06, z=z), Point(x=right, y=.06, z=z)))
        array.markers.append(grid)
        head = Marker(); head.ns = 'hub'; head.id = 2; head.pose.orientation.w = 1.
        head.action = Marker.DELETE
        if self.mode == 'snake' and isinstance(self.head, int) and 0 <= self.head < 8:
            head.header.frame_id = f'cf{231+self.head}'; head.frame_locked = True
            head.action = Marker.ADD; head.type = Marker.TEXT_VIEW_FACING; head.text = 'HEAD'
            head.pose.position.z = .48; head.scale.z = .28
            head.color.r = 1.; head.color.g = .72; head.color.b = .08; head.color.a = 1.
        else: head.header.frame_id = 'world'
        array.markers.append(head)


def main():
    rclpy.init(); node = HubMarkers()
    try: rclpy.spin(node)
    except KeyboardInterrupt: pass
    finally: node.destroy_node(); rclpy.try_shutdown()


if __name__ == '__main__': main()
