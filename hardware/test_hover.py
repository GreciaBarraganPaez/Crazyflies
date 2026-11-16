"""Very short, low-altitude Crazyflie hover test.

Run only in a clear indoor area with propeller guards where possible.
This is intentionally independent from the SwarmGesture launcher.
"""

import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.positioning.motion_commander import MotionCommander
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


URI = "radio://0/100/2M"
HEIGHT_M = 1.00
HOVER_SECONDS = 10.0


def main() -> None:
    cflib.crtp.init_drivers()
    print(f"Connecting to {URI}...")

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
        commander = MotionCommander(scf, default_height=HEIGHT_M)
        airborne = False
        try:
            print(f"Taking off to approximately {HEIGHT_M:.2f} m...")
            commander.take_off(height=HEIGHT_M, velocity=0.2)
            airborne = True
            print(f"Hovering for {HOVER_SECONDS:.1f} seconds. Press Ctrl+C to land early.")
            time.sleep(HOVER_SECONDS)
        except KeyboardInterrupt:
            print("Interrupted; landing now.")
        finally:
            if airborne:
                print("Landing...")
                commander.land(velocity=0.2)

    print("Hover test completed.")


if __name__ == "__main__":
    main()
