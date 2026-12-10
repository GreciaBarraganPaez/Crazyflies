"""ROS 2 -> Crazyflie bridge.

Gazebo/ROS is the source of commands; the physical Crazyflie is only an
actuator.  The bridge deliberately accepts one selected drone and sends
velocity setpoints, never simulator poses.

The node is dry-run by default.  Set ``enable_hardware:=true`` only after the
radio URI, propeller guards, flight area and emergency stop have been checked.
"""

from __future__ import annotations

import math
import threading
import time
from typing import Optional

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, String


def clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def bounded_command(msg: Twist, max_xy: float, max_z: float, max_yaw: float) -> tuple[float, float, float, float]:
    values = (msg.linear.x, msg.linear.y, msg.linear.z, msg.angular.z)
    if not all(math.isfinite(float(v)) for v in values):
        raise ValueError("Twist contains a non-finite value")
    return (clamp(float(msg.linear.x), max_xy), clamp(float(msg.linear.y), max_xy),
            clamp(float(msg.linear.z), max_z), clamp(float(msg.angular.z), max_yaw))


class CrazyflieRosBridge(Node):
    def __init__(self) -> None:
        super().__init__("crazyflie_ros_bridge")
        self.declare_parameter("uri", "radio://0/80/2M/E7E7E7E7E7")
        self.declare_parameter("cmd_vel_topic", "/swarmgesture/hardware/cmd_vel")
        self.declare_parameter("status_topic", "/swarmgesture/hardware/status")
        self.declare_parameter("enable_hardware", False)
        self.declare_parameter("max_xy_speed", 0.5)
        self.declare_parameter("max_z_speed", 0.25)
        self.declare_parameter("max_yaw_rate", 1.0)
        self.declare_parameter("command_timeout", 0.5)
        self.declare_parameter("send_period", 0.05)
        self.declare_parameter("takeoff_height", 0.3)
        self.declare_parameter("takeoff_duration", 2.0)
        self.declare_parameter("land_duration", 2.0)
        self.declare_parameter("auto_land_on_command_timeout", True)

        self._lock = threading.Lock()
        self._command = (0.0, 0.0, 0.0, 0.0)
        self._last_command = 0.0
        self._enabled = False
        self._flying = False
        self._cf = None
        self._scf = None
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None

        cmd_topic = self.get_parameter("cmd_vel_topic").value
        status_topic = self.get_parameter("status_topic").value
        self._status_pub = self.create_publisher(String, status_topic, 10)
        self.create_subscription(Twist, cmd_topic, self._on_cmd_vel, 10)
        self.create_subscription(Bool, "/swarmgesture/hardware/enable", self._on_enable, 10)
        self.create_subscription(Bool, "/swarmgesture/hardware/takeoff", self._on_takeoff, 10)
        self.create_subscription(Bool, "/swarmgesture/hardware/land", self._on_land, 10)
        self.create_subscription(Bool, "/swarmgesture/hardware/emergency_stop", self._on_emergency_stop, 10)
        self._timer = self.create_timer(float(self.get_parameter("send_period").value), self._tick)

        if self.get_parameter("enable_hardware").value:
            self._worker = threading.Thread(target=self._connect, daemon=True)
            self._worker.start()
        else:
            self._publish("DRY_RUN: set enable_hardware:=true after safety checks")

    def _publish(self, text: str) -> None:
        msg = String(); msg.data = text; self._status_pub.publish(msg)

    def _on_enable(self, msg: Bool) -> None:
        with self._lock:
            self._enabled = bool(msg.data)
            if not self._enabled:
                self._command = (0.0, 0.0, 0.0, 0.0)
        self._publish("enabled" if msg.data else "disabled; commanding zero velocity")

    def _on_cmd_vel(self, msg: Twist) -> None:
        try:
            command = bounded_command(msg, float(self.get_parameter("max_xy_speed").value),
                                      float(self.get_parameter("max_z_speed").value),
                                      float(self.get_parameter("max_yaw_rate").value))
        except ValueError as error:
            self.get_logger().warning(str(error)); return
        with self._lock:
            self._command, self._last_command = command, time.monotonic()

    def _on_takeoff(self, msg: Bool) -> None:
        if not msg.data or not self._cf or not self._enabled or self._flying: return
        try:
            self._cf.param.set_value("commander.enHighLevel", "1")
            self._cf.high_level_commander.takeoff(float(self.get_parameter("takeoff_height").value), float(self.get_parameter("takeoff_duration").value))
            self._flying = True
            self._last_command = time.monotonic()
            self._publish("takeoff command sent")
        except Exception as error:
            self.get_logger().error(f"Takeoff failed: {error}"); self._publish("takeoff failed")

    def _on_land(self, msg: Bool) -> None:
        if msg.data: self._land()

    def _land(self) -> None:
        if self._cf:
            try: self._cf.high_level_commander.land(0.04, float(self.get_parameter("land_duration").value))
            except Exception: self._cf.commander.send_stop_setpoint()
            self._flying = False
            self._publish("land command sent")

    def _on_emergency_stop(self, msg: Bool) -> None:
        if not msg.data or not self._cf: return
        self._cf.commander.send_stop_setpoint(); self._flying = False
        self._publish("EMERGENCY STOP: setpoint stream stopped")

    def _connect(self) -> None:
        try:
            import cflib.crtp
            from cflib.crazyflie import Crazyflie
            from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
            cflib.crtp.init_drivers()
            self._scf = SyncCrazyflie(self.get_parameter("uri").value, cf=Crazyflie(rw_cache="./cache"))
            self._scf.open_link()
            self._cf = self._scf.cf
            self._publish("connected; waiting for enable topic")
            while not self._stop.wait(0.2): pass
        except Exception as error:  # radio errors must not take ROS down
            self.get_logger().error(f"Crazyflie connection failed: {error}")
            self._publish("connection failed")
        finally:
            if self._scf:
                try: self._scf.close_link()
                except Exception: pass
            self._cf = None

    def _tick(self) -> None:
        if not self._cf: return
        with self._lock:
            stale = time.monotonic() - self._last_command > float(self.get_parameter("command_timeout").value)
            command = self._command if self._enabled and not stale else (0.0, 0.0, 0.0, 0.0)
        if stale and self._flying and self.get_parameter("auto_land_on_command_timeout").value:
            self.get_logger().warning("Command watchdog expired; landing")
            self._land()
            return
        if self._flying: self._cf.commander.send_velocity_world_setpoint(*command)

    def destroy_node(self):
        self._stop.set()
        if self._cf:
            try:
                if self._flying: self._land()
                self._cf.commander.send_stop_setpoint()
            except Exception: pass
        return super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args); node = CrazyflieRosBridge()
    try: rclpy.spin(node)
    except KeyboardInterrupt: pass
    finally: node.destroy_node(); rclpy.try_shutdown()


if __name__ == "__main__": main()
