"""Low-power individual motor diagnostic; NEVER run with propellers attached."""

import csv
import time
from datetime import datetime
from pathlib import Path

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


POWER = "40000"  # no-props diagnostic value; not a flight command
SECONDS_PER_MOTOR = 2.0
MOTORS = ("m1", "m2", "m3", "m4")


def set_motor(cf, motor: str, value: str, writer=None, log_file=None) -> None:
    cf.param.set_value(f"motorPowerSet.{motor}", value)
    if writer is not None:
        writer.writerow([time.time(), motor, value])
        log_file.flush()


def main() -> None:
    print("SAFETY: confirm all four propellers are removed before continuing.")
    answer = input("Type NO-PROPS to continue: ")
    if answer != "NO-PROPS":
        print("Cancelled.")
        return

    cflib.crtp.init_drivers()
    devices = cflib.crtp.scan_interfaces()
    if not devices:
        print("No Crazyflie found by the Crazyradio.")
        return

    uri = devices[0][0]
    print(f"Using discovered URI: {uri}")
    with SyncCrazyflie(uri, cf=Crazyflie(rw_cache="./cache")) as scf:
        cf = scf.cf
        log_dir = Path(__file__).resolve().parent / "logs"
        log_dir.mkdir(exist_ok=True)
        log_path = log_dir / f"test_motors_no_props_{datetime.now():%Y%m%d_%H%M%S}.csv"
        log_file = log_path.open("w", newline="", encoding="utf-8")
        log_writer = csv.writer(log_file)
        log_writer.writerow(["timestamp", "parameter", "value"])
        log_file.flush()
        print(f"Motor-test log: {log_path}")
        try:
            cf.param.set_value("motorPowerSet.enable", "1")
            log_writer.writerow([time.time(), "enable", "1"])
            log_file.flush()
            for motor in MOTORS:
                print(f"Testing {motor} for {SECONDS_PER_MOTOR:.1f}s...")
                set_motor(cf, motor, POWER, log_writer, log_file)
                time.sleep(SECONDS_PER_MOTOR)
                set_motor(cf, motor, "0", log_writer, log_file)
                time.sleep(0.3)
        finally:
            for motor in MOTORS:
                set_motor(cf, motor, "0", log_writer, log_file)
            cf.param.set_value("motorPowerSet.enable", "0")
            log_writer.writerow([time.time(), "enable", "0"])
            log_file.flush()
            log_file.close()
            print("All motor outputs set to zero.")

    print("Motor test completed. Do not fly until all four motors respond.")


if __name__ == "__main__":
    main()
