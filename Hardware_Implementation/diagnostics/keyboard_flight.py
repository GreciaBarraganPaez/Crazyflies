"""Keyboard flight controller for a Crazyflie.

This is manual velocity control. It does not hold an absolute height and is
not a replacement for a Flow Deck. Test only in a clear area.
"""

import msvcrt
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


URI = "radio://0/100/2M"
SPEED = 0.20
PERIOD = 0.1


def main() -> None:
    cflib.crtp.init_drivers()
    print("Connecting...")

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
        commander = scf.cf.commander
        print("Connected. Controls: arrows, L=land, Esc=emergency stop.")
        print("Keep the terminal focused. Ctrl+C also stops the script.")
        print("Arming in 1 second...")
        time.sleep(1.0)

        # Reset stale supervisor state and prime the commander with zero thrust
        # before requesting a new arm cycle.
        scf.cf.supervisor.send_arming_request(False)
        for _ in range(5):
            commander.send_setpoint(0, 0, 0, 0)
            time.sleep(PERIOD)
        scf.cf.supervisor.send_arming_request(True)
        time.sleep(1.0)

        active = (0.0, 0.0, 0.0)
        active_until = 0.0
        try:
            while True:
                if msvcrt.kbhit():
                    key = msvcrt.getwch()
                    if key == "\x1b":  # Esc: immediate stop setpoint
                        print("Emergency stop.")
                        commander.send_stop_setpoint()
                        scf.cf.supervisor.send_arming_request(False)
                        return
                    if key in ("l", "L"):
                        print("Landing...")
                        for _ in range(20):
                            commander.send_hover_setpoint(0.0, 0.0, 0.0, -SPEED)
                            time.sleep(PERIOD)
                        commander.send_stop_setpoint()
                        scf.cf.supervisor.send_arming_request(False)
                        return
                    if key == "\xe0" and msvcrt.kbhit():
                        key = msvcrt.getwch()
                        if key == "H":       # Up
                            active = (0.0, 0.0, SPEED)
                        elif key == "P":     # Down
                            active = (0.0, 0.0, -SPEED)
                        elif key == "K":     # Left
                            active = (0.0, SPEED, 0.0)
                        elif key == "M":     # Right
                            active = (0.0, -SPEED, 0.0)
                        active_until = time.monotonic() + 0.4

                if time.monotonic() >= active_until:
                    active = (0.0, 0.0, 0.0)
                vx, vy, vz = active
                commander.send_hover_setpoint(vx, vy, 0.0, vz)
                time.sleep(PERIOD)
        except KeyboardInterrupt:
            print("Ctrl+C: emergency stop.")
            commander.send_stop_setpoint()
            scf.cf.supervisor.send_arming_request(False)


if __name__ == "__main__":
    main()
