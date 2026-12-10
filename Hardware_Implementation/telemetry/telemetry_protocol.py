"""Validated, read-only telemetry packets shared by Windows and ROS/WSL."""

from dataclasses import asdict, dataclass
import json
import math
import re

VERSION = 1
_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")
_FIELDS = {
    "version",
    "drone_name",
    "sent_at",
    "battery_v",
    "roll_deg",
    "pitch_deg",
    "yaw_deg",
}


@dataclass(frozen=True)
class HardwareTelemetry:
    drone_name: str
    sent_at: float
    battery_v: float
    roll_deg: float
    pitch_deg: float
    yaw_deg: float


def _validate(telemetry: HardwareTelemetry) -> None:
    if not isinstance(telemetry.drone_name, str) or not _NAME_PATTERN.fullmatch(telemetry.drone_name):
        raise ValueError("drone_name must contain 1-32 letters, digits, '_' or '-'")
    for field in ("sent_at", "battery_v", "roll_deg", "pitch_deg", "yaw_deg"):
        value = getattr(telemetry, field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be a finite number")
        try:
            finite = math.isfinite(value)
        except OverflowError as error:
            raise ValueError(f"{field} must be a finite number") from error
        if not finite:
            raise ValueError(f"{field} must be a finite number")


def encode_telemetry(telemetry: HardwareTelemetry) -> bytes:
    _validate(telemetry)
    payload = asdict(telemetry)
    payload["version"] = VERSION
    return json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")


def decode_telemetry(data: bytes) -> HardwareTelemetry:
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("telemetry must be UTF-8 JSON") from error
    if not isinstance(payload, dict) or set(payload) != _FIELDS:
        raise ValueError("telemetry packet has an invalid shape")
    if type(payload["version"]) is not int or payload["version"] != VERSION:
        raise ValueError("unsupported telemetry version")
    telemetry = HardwareTelemetry(
        drone_name=payload["drone_name"],
        sent_at=payload["sent_at"],
        battery_v=payload["battery_v"],
        roll_deg=payload["roll_deg"],
        pitch_deg=payload["pitch_deg"],
        yaw_deg=payload["yaw_deg"],
    )
    _validate(telemetry)
    return telemetry
