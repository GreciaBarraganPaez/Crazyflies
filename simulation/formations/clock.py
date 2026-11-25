"""Analog clock formation showing the local time at startup."""
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import math

CENTER_Z = 3.8  # Keep the lower face high enough for certified moving transitions.
RADIUS = 2.5

def _point(angle, radius, depth=0.0):
    # RViz's front-facing view presents the simulation X axis mirrored from
    # the camera convention used for the clock. Negating X keeps 12 at the top
    # while placing 3 on the visual right and 9 on the visual left.
    return (-radius * math.sin(angle), depth, CENTER_Z + radius * math.cos(angle))

def geometry(now=None):
    if now is None:
        timezone_name = os.environ.get('SWARMGESTURE_TIMEZONE', 'Europe/Berlin')
        now = datetime.now(ZoneInfo(timezone_name))
    minute = now.minute + now.second / 60.0
    hour = (now.hour % 12) + minute / 60.0
    minute_angle = 2 * math.pi * minute / 60.0
    hour_angle = 2 * math.pi * hour / 12.0
    # Keep the 12 face markers evenly spaced. The remaining seven drones are
    # Split between two center markers and two hands. The hour hand is short
    # and uses two drones; the minute hand is longer and uses three.
    points = [_point(2 * math.pi * i / 12.0, RADIUS) for i in range(12)]
    # Same x/z location in the front view; depth separates the two drones.
    points += [(0.0, -0.40, CENTER_Z), (0.0, 0.40, CENTER_Z)]
    # Keep both hands clearly inside the face. Different radial samples avoid
    # exact overlaps when the two hands point in nearly the same direction.
    points += [_point(hour_angle, radius, 0.40)
               for radius in (0.55, 1.10)]
    points += [_point(minute_angle, radius, -0.40)
               for radius in (0.65, 1.25, 1.85)]
    return tuple(points)

def evaluate(point, phase, velocity, acceleration):
    return point, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
