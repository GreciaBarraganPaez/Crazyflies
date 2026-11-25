"""Safe Crazyflie connectivity test.

This script only scans, connects briefly, and disconnects. It does not arm,
start motors, take off, or send flight commands.
"""

import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


def main() -> None:
    print("Initializing Crazyradio drivers...")
    cflib.crtp.init_drivers()

    print("Scanning for Crazyflie devices...")
    devices = cflib.crtp.scan_interfaces()
    if not devices:
        print("No Crazyflie found.")
        return

    for uri, description in devices:
        print(f"Found: {uri} ({description})")

    uri = devices[0][0]
    print(f"Connecting to {uri}...")
    with SyncCrazyflie(uri, cf=Crazyflie(rw_cache="./cache")):
        print("Connection successful!")
        print("Crazyflie is responding.")
        time.sleep(3)

    print("Disconnected successfully.")


if __name__ == "__main__":
    main()
