"""Low-power individual motor diagnostic; NEVER run with propellers attached."""

import argparse
import csv
import time
import threading
from datetime import datetime
from pathlib import Path

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


URI = "radio://0/80/2M/E7E7E7E7E7"
POWER = "4000"  # low diagnostic value; not a flight command
SECONDS_PER_MOTOR = 2.0
MOTORS = ("m1", "m2", "m3", "m4")


def set_motor(cf, motor: str, value: str) -> None:
    cf.param.set_value(f"motorPowerSet.{motor}", value)


def disable_motor_override(cf) -> None:
    parameter = "motorPowerSet.enable"
    # Finish the initial parameter download before listening for the write reply.
    cf.param.get_value(parameter, timeout=5)
    confirmed = threading.Event()

    def updated(_name, value):
        if int(value) == 0:
            confirmed.set()

    cf.param.add_update_callback(group="motorPowerSet", name="enable", cb=updated)
    try:
        cf.param.set_value(parameter, "0")
        if not confirmed.wait(timeout=5):
            raise RuntimeError(
                "The Crazyflie did not confirm that manual motor control is off. "
                "Power-cycle the Crazyflie before using the flight bridge."
            )
    finally:
        cf.param.remove_update_callback(group="motorPowerSet", name="enable", cb=updated)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', default=URI)
    parser.add_argument('--power', default=POWER,
                        help='PWM value from 0 to 65535; keep propellers removed')
    args = parser.parse_args()
    print("SAFETY: confirm all four propellers are removed before continuing.")
    answer = input("Type NO-PROPS to continue: ")
    if answer != "NO-PROPS":
        print("Cancelled.")
        return

    cflib.crtp.init_drivers()
    with SyncCrazyflie(args.uri, cf=Crazyflie(rw_cache="./cache")) as scf:
        cf = scf.cf
        log_path = Path('Hardware_Implementation/logs') / f'motor_test_{datetime.now():%Y%m%d_%H%M%S}.csv'
        log_path.parent.mkdir(parents=True, exist_ok=True)
        pwm_names = tuple(f'motor.{motor}' for motor in MOTORS)
        rpm_candidates = (
            tuple(f'rpm.{motor}' for motor in MOTORS),
            tuple(f'motor.{motor}_rpm' for motor in MOTORS),
        )
        available = lambda name: cf.log.toc.get_element_by_complete_name(name) is not None
        rpm_names = next((names for names in rpm_candidates if all(available(name) for name in names)), ())
        log_config = LogConfig(name='MotorDiagnostic', period_in_ms=100)
        for name in pwm_names:
            if available(name):
                log_config.add_variable(name)
        for name in rpm_names:
            log_config.add_variable(name)
        latest = {}
        latest_lock = threading.Lock()

        def received(_, data, __):
            with latest_lock:
                latest.clear()
                latest.update(data)

        errors = []
        log_config.data_received_cb.add_callback(received)
        log_config.error_cb.add_callback(lambda _, error: errors.append(str(error)))
        cf.log.add_config(log_config)
        try:
            log_config.start()
            cf.param.set_value("motorPowerSet.enable", "1")
            with log_path.open('w', newline='', encoding='utf-8') as file:
                writer = csv.writer(file)
                writer.writerow(['time', 'motor', 'commanded_pwm', 'logged_pwm', 'logged_rpm'])
                for motor in MOTORS:
                    print(f"Testing {motor} for {SECONDS_PER_MOTOR:.1f}s...")
                    set_motor(cf, motor, args.power)
                    end = time.monotonic() + SECONDS_PER_MOTOR
                    while time.monotonic() < end:
                        with latest_lock:
                            sample = dict(latest)
                        pwm = sample.get(f'motor.{motor}', 'n/a')
                        rpm = sample.get(rpm_names[MOTORS.index(motor)], 'unavailable') if rpm_names else 'unavailable'
                        print(f"  {motor}: pwm={pwm} rpm={rpm}", flush=True)
                        writer.writerow([time.time(), motor, args.power, pwm, rpm])
                        file.flush()
                        time.sleep(0.25)
                    set_motor(cf, motor, "0")
                    time.sleep(0.3)
        finally:
            try:
                log_config.stop()
            except Exception:
                pass
            for motor in MOTORS:
                set_motor(cf, motor, "0")
            disable_motor_override(cf)
            print("Zero PWM sent to all four motors. Crazyflie confirmed manual motor control is off.")

        if errors:
            print(f"Motor log error: {'; '.join(errors)}")
        if not rpm_names:
            print("RPM variables are not exposed by this firmware; PWM was logged instead.")
        print(f"Motor log: {log_path}")

    print("Motor test completed. Compare PWM and RPM for each motor; do not fly until all four respond.")


if __name__ == "__main__":
    main()
