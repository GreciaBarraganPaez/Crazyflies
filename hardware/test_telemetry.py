"""Read-only Crazyflie telemetry test.

Reads battery voltage and attitude for a few seconds. No flight commands are
sent and the motors are not activated.
"""

import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


URI = "radio://0/100/2M"


def main() -> None:
    cflib.crtp.init_drivers()
    print(f"Connecting to {URI}...")

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
        log_config = LogConfig(name="SafeTelemetry", period_in_ms=500)
        log_config.add_variable("pm.vbat", "float")
        log_config.add_variable("stabilizer.roll", "float")
        log_config.add_variable("stabilizer.pitch", "float")
        log_config.add_variable("stabilizer.yaw", "float")

        def on_data(timestamp, data, _log_config):
            print(
                f"{timestamp} ms | battery={data['pm.vbat']:.2f} V | "
                f"roll={data['stabilizer.roll']:.1f} | "
                f"pitch={data['stabilizer.pitch']:.1f} | "
                f"yaw={data['stabilizer.yaw']:.1f}"
            )

        def on_error(_log_config, error):
            print(f"Telemetry error: {error}")

        log_config.data_received_cb.add_callback(on_data)
        log_config.error_cb.add_callback(on_error)
        scf.cf.log.add_config(log_config)
        log_config.start()
        print("Reading telemetry for 10 seconds...")
        time.sleep(10)
        log_config.stop()

    print("Telemetry test completed safely.")


if __name__ == "__main__":
    main()
