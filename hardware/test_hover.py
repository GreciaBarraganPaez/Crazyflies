"""Manual keyboard flight for a bare Crazyflie (no Flow deck). Windows only.

SAFETY
- Use propeller guards, fly in a clear indoor space, stay close to the drone.
- There is NO height or position hold. You control thrust yourself.
- SPACE cuts the motors immediately. X quits (also cuts the motors).

CONTROLS
  W / S   : increase / decrease thrust
  A / D   : roll left / right
  Q / E   : yaw left / right
  SPACE   : emergency motor cut (thrust = 0)
  X       : quit

Thrust remains at its current value until changed.
"""

import msvcrt
import csv
import queue
import threading
import time
from datetime import datetime
from pathlib import Path

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

URI = "radio://0/100/2M"

# --- Tuning (keep these small at first) ---
SEND_PERIOD_S = 0.05      # 20 Hz setpoint rate
THRUST_STEP = 1000
START_THRUST = 0
THRUST_MAX = 60000
TILT_DEG = 5.0
YAW_RATE_DPS = 60.0       # yaw rate while a key is held
KEY_HOLD_S = 0.15         # how long a key press stays "active"
MAX_FLIGHT_S = 120.0      # automatic stop after this time


def main() -> None:
    cflib.crtp.init_drivers()
    print(f"Connecting to {URI}...")

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
        cf = scf.cf
        link_alive = {"ok": True}
        cf.connection_lost.add_callback(lambda *_: link_alive.update(ok=False))
        cf.disconnected.add_callback(lambda *_: link_alive.update(ok=False))

        # Ensure direct motor-test override is disabled before normal flight.
        # If a previous motor test was interrupted, this mode can suppress
        # normal commander output even though the Crazyflie is armed.
        try:
            cf.param.set_value("motorPowerSet.enable", "0")
            time.sleep(0.2)
        except KeyError:
            pass

        # Firmware-side flight-state diagnostics.
        status_log = None
        status_names = []
        for name in ("supervisor.info", "stabilizer.thrust", "stabilizer.roll",
                     "stabilizer.pitch", "stabilizer.yaw", "motor.m1", "motor.m2",
                     "motor.m3", "motor.m4"):
            try:
                if cf.log.toc.get_element_by_complete_name(name):
                    status_names.append(name)
            except (KeyError, AttributeError):
                pass
        if status_names:
            log_dir = Path(__file__).resolve().parent / "logs"
            log_dir.mkdir(exist_ok=True)
            log_path = log_dir / f"test_hover_{datetime.now():%Y%m%d_%H%M%S}.csv"
            log_file = log_path.open("w", newline="", encoding="utf-8")
            log_writer = csv.writer(log_file)
            log_writer.writerow(["timestamp", "supervisor_info", "flags", "thrust",
                                 "roll", "pitch", "yaw",
                                 "motor_m1", "motor_m2", "motor_m3", "motor_m4"])
            log_file.flush()
            print(f"Flight log: {log_path}", flush=True)

            status_log = LogConfig(name="FlightStatus", period_in_ms=200)
            for name in status_names:
                status_log.add_variable(name)

            def status_received(timestamp, data, logconf):
                info = int(data.get("supervisor.info", 0))
                flags = []
                if info & 0x01:
                    flags.append("can_arm")
                if info & 0x02:
                    flags.append("armed")
                if info & 0x04:
                    flags.append("auto_armed")
                if info & 0x08:
                    flags.append("can_fly")
                if info & 0x10:
                    flags.append("flying")
                if info & 0x20:
                    flags.append("tumbled")
                if info & 0x40:
                    flags.append("locked")
                if info & 0x80:
                    flags.append("crashed")
                motor_values = [data.get(f"motor.m{i}", "?") for i in range(1, 5)]
                log_writer.writerow([
                    timestamp, f"0x{info:02x}", ",".join(flags),
                    data.get("stabilizer.thrust", "?"),
                    data.get("stabilizer.roll", "?"),
                    data.get("stabilizer.pitch", "?"),
                    data.get("stabilizer.yaw", "?"),
                    *motor_values
                ])
                log_file.flush()
                print(f"STATUS info=0x{info:02x} [{','.join(flags) or 'none'}] "
                      f"thrust={data.get('stabilizer.thrust', '?')} "
                      f"rpy=({data.get('stabilizer.roll', '?')},"
                      f"{data.get('stabilizer.pitch', '?')},"
                      f"{data.get('stabilizer.yaw', '?')}) "
                      f"motors={motor_values}", flush=True)

            status_log.data_received_cb.add_callback(status_received)
            status_log.error_cb.add_callback(lambda timestamp, msg, logconf: print(f"STATUS LOG ERROR: {msg}", flush=True))
            try:
                cf.log.add_config(status_log)
                status_log.start()
            except (KeyError, AttributeError) as exc:
                print(f"Flight-status logging unavailable: {exc}", flush=True)
                status_log = None

        # Reset any stale arming state from a previous session.
        cf.supervisor.send_arming_request(False)
        time.sleep(0.2)

        # Prime the commander with zero-thrust setpoints before arming.
        # This prevents the firmware thrust-protection gate from ignoring
        # the first non-zero command after the radio link is opened.
        for _ in range(20):
            cf.commander.send_setpoint(0, 0, 0, 0)
            time.sleep(SEND_PERIOD_S)

        cf.supervisor.send_arming_request(True)
        time.sleep(1.0)

        for _ in range(10):
            cf.commander.send_setpoint(0, 0, 0, 0)
            time.sleep(SEND_PERIOD_S)

        print(__doc__)
        print("Ready. Hold W/S/A/D to move. Press SPACE to cut.")

        thrust = START_THRUST
        roll = pitch = yaw = 0.0
        last_tilt_key = 0.0
        start = time.time()
        key_queue = queue.Queue()

        def read_keys() -> None:
            while True:
                key_queue.put(msvcrt.getwch().lower())

        threading.Thread(target=read_keys, daemon=True).start()

        try:
            while link_alive["ok"] and (time.time() - start) < MAX_FLIGHT_S:
                now = time.time()

                while True:
                    try:
                        key = key_queue.get_nowait()
                    except queue.Empty:
                        break
                    if key == "x":
                        raise KeyboardInterrupt
                    elif key == " ":
                        thrust = 0
                        roll = pitch = yaw = 0.0
                        print("MOTOR CUT")
                    elif key == "w":
                        thrust = min(thrust + THRUST_STEP, THRUST_MAX)
                        print(f"Detected W -> thrust={thrust}")
                    elif key == "s":
                        thrust = max(thrust - THRUST_STEP, 0)
                        print(f"Detected S -> thrust={thrust}")
                    elif key in "adqe":
                        last_tilt_key = now
                        roll = pitch = yaw = 0.0
                        if key == "d":
                            roll = TILT_DEG
                        elif key == "a":
                            roll = -TILT_DEG
                        elif key == "e":
                            yaw = YAW_RATE_DPS
                        elif key == "q":
                            yaw = -YAW_RATE_DPS

                # Release tilt/yaw shortly after the key stops repeating
                if now - last_tilt_key > KEY_HOLD_S:
                    roll = pitch = yaw = 0.0

                cf.commander.send_setpoint(roll, pitch, yaw, int(thrust))
                time.sleep(SEND_PERIOD_S)

        except KeyboardInterrupt:
            print("Quitting.")
        finally:
            if status_log is not None:
                try:
                    status_log.stop()
                except Exception:
                    pass
            if "log_file" in locals():
                log_file.close()
            for _ in range(5):
                cf.commander.send_setpoint(0, 0, 0, 0)
                time.sleep(0.05)
            cf.commander.send_stop_setpoint()
            cf.supervisor.send_arming_request(False)
            print("Motors stopped.")


if __name__ == "__main__":
    main()
