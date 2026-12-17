"""Expose fresh hub state and bounded virtual velocities to the Windows bridge."""

from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.time import Time
from std_msgs.msg import Bool, String
from tf2_ros import Buffer, TransformException, TransformListener


class VirtualVelocityAdapter(Node):
    def __init__(self, stream=False) -> None:
        super().__init__('virtual_velocity_adapter')
        self.declare_parameter('virtual_frame', 'cf231')
        self.declare_parameter('fixed_frame', 'world')
        self.declare_parameter('output_topic', '/swarmgesture/hardware/cmd_vel')
        self.declare_parameter('max_xy_speed', 0.5)
        self.declare_parameter('max_z_speed', 0.25)
        self.declare_parameter('publish_period', 0.05)
        self._tf = Buffer()
        self._listener = TransformListener(self._tf, self)
        self._publisher = self.create_publisher(Twist, self.get_parameter('output_topic').value, 10)
        self._stream = stream
        self._active_publisher = self.create_publisher(Bool, '/swarmgesture/hardware/active', 10)
        self._status_subscription = self.create_subscription(
            String, '/swarmgesture/hub/status', self._on_status, 1
        )
        self._status = None
        self._previous = None
        self._timer = self.create_timer(
            self.get_parameter('publish_period').value, self._publish_velocity,
            clock=Clock(clock_type=ClockType.STEADY_TIME)
        )

    def _on_status(self, message):
        try:
            status = json.loads(message.data)
            session = status['session']
            state = status['state']
            if not isinstance(session, str) or not isinstance(state, str):
                return
        except (ValueError, KeyError, TypeError):
            return
        if self._status is None or session != self._status[0]:
            self._previous = None
        self._status = session, state, time.monotonic()

    def _publish_velocity(self) -> None:
        self._active_publisher.publish(Bool(data=True))
        try:
            transform = self._tf.lookup_transform(
                self.get_parameter('fixed_frame').value,
                self.get_parameter('virtual_frame').value,
                Time(),
            )
        except TransformException:
            return
        now = time.monotonic()
        if self._status is None or now - self._status[2] > 0.35:
            return
        session, state, _ = self._status
        stamp = transform.header.stamp
        stamp_ns = stamp.sec * 10**9 + stamp.nanosec
        age = (self.get_clock().now().nanoseconds - stamp_ns) / 1e9
        position = transform.transform.translation
        xyz = (position.x, position.y, position.z)
        if not -0.10 <= age <= 0.35 or not all(math.isfinite(v) for v in xyz):
            self._previous = None
            return
        previous = self._previous
        if previous is not None and stamp_ns == previous[0]:
            return  # A paused simulator must not keep the physical watchdog alive.
        self._previous = stamp_ns, xyz
        if previous is None:
            return
        dt = (stamp_ns - previous[0]) / 1e9
        if not 0 < dt <= 0.35:
            return
        vx, vy, vz = ((current - old) / dt for current, old in zip(xyz, previous[1]))
        xy_limit = self.get_parameter('max_xy_speed').value
        z_limit = self.get_parameter('max_z_speed').value
        speed = math.hypot(vx, vy)
        if speed > xy_limit:
            vx, vy = vx * xy_limit / speed, vy * xy_limit / speed
        vz = max(-z_limit, min(z_limit, vz))
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.linear.z = vx, vy, vz
        self._publisher.publish(msg)
        if self._stream:
            print('SWARMGESTURE ' + json.dumps({
                'session': session, 'state': state, 'sent_at': time.time(),
                'position': list(xyz), 'velocity': [vx, vy, vz],
            }, allow_nan=False), flush=True)


def main(args=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stream', action='store_true')
    options, ros_args = parser.parse_known_args(args)
    rclpy.init(args=ros_args)
    node = VirtualVelocityAdapter(stream=options.stream)
    disconnected = threading.Event()
    if options.stream:
        def watch_parent():
            while sys.stdin.buffer.read(1):
                pass
            disconnected.set()

        threading.Thread(target=watch_parent, daemon=True).start()
    try:
        while rclpy.ok() and not disconnected.is_set():
            rclpy.spin_once(node, timeout_sec=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
