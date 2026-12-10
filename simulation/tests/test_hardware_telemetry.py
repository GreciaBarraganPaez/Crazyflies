import json
import unittest

from Hardware_Implementation.telemetry.telemetry_protocol import (
    HardwareTelemetry,
    decode_telemetry,
    encode_telemetry,
)


class HardwareTelemetryProtocolTests(unittest.TestCase):
    def setUp(self):
        self.packet = HardwareTelemetry(
            drone_name="cf240",
            sent_at=1796140000.5,
            battery_v=3.92,
            roll_deg=1.5,
            pitch_deg=-2.0,
            yaw_deg=45.0,
        )

    def test_round_trip(self):
        self.assertEqual(decode_telemetry(encode_telemetry(self.packet)), self.packet)

    def test_rejects_malformed_or_unsupported_packets(self):
        unsupported = json.loads(encode_telemetry(self.packet))
        unsupported["version"] = 99
        packets = (b"not json", json.dumps(unsupported).encode("utf-8"))
        for data in packets:
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode_telemetry(data)

    def test_rejects_non_finite_measurements(self):
        with self.assertRaises(ValueError):
            encode_telemetry(
                HardwareTelemetry(
                    drone_name="cf240",
                    sent_at=1.0,
                    battery_v=float("nan"),
                    roll_deg=0.0,
                    pitch_deg=0.0,
                    yaw_deg=0.0,
                )
            )

    def test_rejects_unknown_packet_fields(self):
        payload = json.loads(encode_telemetry(self.packet))
        payload["position"] = [0.0, 0.0, 0.0]
        with self.assertRaises(ValueError):
            decode_telemetry(json.dumps(payload).encode("utf-8"))

    def test_rejects_unrepresentably_large_numeric_fields(self):
        payload = json.loads(encode_telemetry(self.packet))
        payload["battery_v"] = 10**1000
        with self.assertRaises(ValueError):
            decode_telemetry(json.dumps(payload).encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
