"""Read Crazyflie supervisor state without arming or moving motors."""

import argparse
import sys
import threading

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


def decode(info: int) -> str:
    states = (
        (0x001, "can_arm"),
        (0x002, "armed"),
        (0x004, "auto_armed"),
        (0x008, "can_fly"),
        (0x010, "flying"),
        (0x020, "tumbled"),
        (0x040, "locked"),
        (0x080, "crashed"),
        (0x100, "hl_active"),
        (0x200, "trajectory_finished"),
        (0x400, "hl_disabled"),
    )
    return ",".join(name for bit, name in states if info & bit) or "none"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', required=True)
    args = parser.parse_args()
    cflib.crtp.init_drivers()
    uri = args.uri
    print(f"Connecting to {uri}...")
    with SyncCrazyflie(uri, cf=Crazyflie(rw_cache="./cache")) as scf:
        log = LogConfig(name="SupervisorDiagnostic", period_in_ms=200)
        log.add_variable("supervisor.info")
        complete = threading.Event()
        samples = []
        errors = []

        def received(timestamp, data, _logconf):
            info = int(data["supervisor.info"])
            samples.append(info)
            print(f"{timestamp}: info=0x{info:03x} [{decode(info)}]", flush=True)
            if len(samples) >= 5:
                complete.set()

        def failed(_logconf, error):
            errors.append(error)
            complete.set()

        log.data_received_cb.add_callback(received)
        log.error_cb.add_callback(failed)
        scf.cf.log.add_config(log)
        log.start()
        try:
            print("Waiting for supervisor telemetry. No motor commands are sent.", flush=True)
            complete.wait(timeout=15)
        finally:
            log.stop()
        if errors or len(samples) < 5 or not scf.is_link_open():
            print(f"Supervisor telemetry failed: {errors or 'insufficient samples or link lost'}",
                  file=sys.stderr)
            return 1
        if any(info & (0x010 | 0x020 | 0x040 | 0x080) for info in samples):
            print("Unexpected flight or fault in supervisor telemetry.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
