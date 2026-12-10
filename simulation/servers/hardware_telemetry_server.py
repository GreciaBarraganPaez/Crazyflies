"""Receive read-only telemetry for one selected physical Crazyflie."""

from dataclasses import asdict
import json
import socket
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from Hardware_Implementation.telemetry.telemetry_protocol import decode_telemetry


class HardwareTelemetryServer(Node):
    def __init__(self):
        super().__init__("swarmgesture_hardware_telemetry")
        self.declare_parameter("selected_drone", "")
        self.declare_parameter("bind_address", "0.0.0.0")
        self.declare_parameter("port", 5056)
        self.selected_drone = self.get_parameter("selected_drone").value
        bind_address = self.get_parameter("bind_address").value
        port = self.get_parameter("port").value
        if not self.selected_drone:
            raise ValueError("ROS parameter selected_drone is required")
        if not 1024 <= port <= 65535:
            raise ValueError("ROS parameter port must be in 1024..65535")

        self.publisher = self.create_publisher(String, "/swarmgesture/hardware/telemetry", 10)
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((bind_address, port))
        self.socket.setblocking(False)
        self.last_packet_at = 0.0
        self.last_packet_monotonic = time.monotonic()
        self.last_warning_at = 0.0
        self.timer = self.create_timer(0.05, self._receive)
        self.get_logger().info(
            f"Selected physical telemetry identity: {self.selected_drone}; "
            f"listening on {bind_address}:{port}"
        )

    def _warn(self, message):
        now = time.monotonic()
        if now - self.last_warning_at >= 2.0:
            self.get_logger().warning(message)
            self.last_warning_at = now

    def _receive(self):
        for _ in range(32):
            try:
                data, _source = self.socket.recvfrom(2048)
            except BlockingIOError:
                return
            try:
                telemetry = decode_telemetry(data)
            except ValueError as error:
                self._warn(f"Ignored invalid telemetry packet: {error}")
                continue
            if telemetry.drone_name != self.selected_drone:
                self._warn(f"Ignored telemetry for unselected drone {telemetry.drone_name}")
                continue
            now = time.time()
            if now - telemetry.sent_at > 2.0 or telemetry.sent_at - now > 2.0:
                self._warn("Ignored stale or future-dated hardware telemetry")
                continue
            if telemetry.sent_at <= self.last_packet_at:
                continue
            message = String()
            message.data = json.dumps(asdict(telemetry), separators=(",", ":"), allow_nan=False)
            self.publisher.publish(message)
            self.last_packet_at = telemetry.sent_at
            self.last_packet_monotonic = time.monotonic()
        if time.monotonic() - self.last_packet_monotonic > 3.0:
            self._warn(f"No fresh telemetry received for selected drone {self.selected_drone}")

    def destroy_node(self):
        self.socket.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = HardwareTelemetryServer()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
