"""Low-power individual motor diagnostic; NEVER run with propellers attached."""

import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


URI = "radio://0/100/2M"
POWER = "4000"  # low diagnostic value; not a flight command
SECONDS_PER_MOTOR = 2.0
MOTORS = ("m1", "m2", "m3", "m4")


def set_motor(cf, motor: str, value: str) -> None:
    cf.param.set_value(f"motorPowerSet.{motor}", value)


def main() -> None:
    print("SAFETY: confirm all four propellers are removed before continuing.")
    answer = input("Type NO-PROPS to continue: ")
    if answer != "NO-PROPS":
        print("Cancelled.")
        return

    cflib.crtp.init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
        cf = scf.cf
        try:
            cf.param.set_value("motorPowerSet.enable", "1")
            for motor in MOTORS:
                print(f"Testing {motor} for {SECONDS_PER_MOTOR:.1f}s...")
                set_motor(cf, motor, POWER)
                time.sleep(SECONDS_PER_MOTOR)
                set_motor(cf, motor, "0")
                time.sleep(0.3)
        finally:
            for motor in MOTORS:
                set_motor(cf, motor, "0")
            cf.param.set_value("motorPowerSet.enable", "0")
            print("All motor outputs set to zero.")

    print("Motor test completed. Do not fly until all four motors respond.")


if __name__ == "__main__":
    main()
