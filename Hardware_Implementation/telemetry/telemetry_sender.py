"""Send read-only Crazyflie battery/attitude telemetry to the ROS bridge."""

import argparse
import socket
import threading
import time

from Hardware_Implementation.telemetry.telemetry_protocol import HardwareTelemetry, encode_telemetry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scan", action="store_true", help="List visible Crazyflies and exit")
    mode.add_argument("--uri", help="Explicit radio URI of the Crazyflie to monitor")
    parser.add_argument("--drone-name", help="ROS fleet name assigned to this physical drone")
    parser.add_argument("--host", help="WSL IPv4 address running the telemetry receiver")
    parser.add_argument("--port", type=int, default=5056)
    args = parser.parse_args()

    if not 1024 <= args.port <= 65535:
        parser.error("port must be in 1024..65535")
    if args.uri and (not args.drone_name or not args.host):
        parser.error("--uri requires --drone-name and --host")
    if args.uri:
        try:
            encode_telemetry(
                HardwareTelemetry(args.drone_name, time.time(), 0.0, 0.0, 0.0, 0.0)
            )
        except ValueError as error:
            parser.error(str(error))

    import cflib.crtp
    from cflib.crazyflie import Crazyflie
    from cflib.crazyflie.log import LogConfig
    from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

    cflib.crtp.init_drivers()
    if args.scan:
        devices = cflib.crtp.scan_interfaces()
        if not devices:
            print("No Crazyflie found.")
        for uri, description in devices:
            print(f"{uri} ({description})")
        return

    destination = (args.host, args.port)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    stop_event = threading.Event()
    send_error = []
    print(f"Connecting to {args.uri}; telemetry only, no flight commands.")

    try:
        with SyncCrazyflie(args.uri, cf=Crazyflie()) as scf:
            log_config = LogConfig(name="SwarmGestureTelemetry", period_in_ms=500)
            for variable in ("pm.vbat", "stabilizer.roll", "stabilizer.pitch", "stabilizer.yaw"):
                log_config.add_variable(variable, "float")

            def on_data(_timestamp, data, _log_config):
                packet = HardwareTelemetry(
                    drone_name=args.drone_name,
                    sent_at=time.time(),
                    battery_v=float(data["pm.vbat"]),
                    roll_deg=float(data["stabilizer.roll"]),
                    pitch_deg=float(data["stabilizer.pitch"]),
                    yaw_deg=float(data["stabilizer.yaw"]),
                )
                try:
                    udp.sendto(encode_telemetry(packet), destination)
                except (OSError, ValueError) as error:
                    send_error.append(error)
                    stop_event.set()

            def on_error(_log_config, error):
                print(f"Telemetry log error: {error}", flush=True)
                stop_event.set()

            log_config.data_received_cb.add_callback(on_data)
            log_config.error_cb.add_callback(on_error)
            scf.cf.log.add_config(log_config)
            log_config.start()
            print(
                f"Sending read-only telemetry for {args.drone_name} "
                f"to {args.host}:{args.port}; press Ctrl+C to stop.",
                flush=True,
            )
            try:
                while not stop_event.wait(0.25):
                    pass
            except KeyboardInterrupt:
                print("\nStopping telemetry.")
            finally:
                log_config.stop()
    finally:
        udp.close()

    if send_error:
        raise RuntimeError(f"Could not encode or send telemetry to {destination}") from send_error[0]


if __name__ == "__main__":
    main()
