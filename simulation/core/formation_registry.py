"""Shared preview formation metadata. Models are pure functions of phase.

Keep IDs stable: the installed firmware and preview protocol use these values.
Assigned resting geometry remains in static_shapes for the physics fallback.
"""
from dataclasses import dataclass
from typing import Callable
import math
import os
from simulation.formations import heart, sine, spiral, moon, helix, clock, circle


@dataclass(frozen=True)
class Formation:
    name: str
    gesture: str
    period: float
    entry_id: int
    loop_id: int
    blend_id: int
    pieces: int
    evaluate: Callable
    supports_blending: bool = True


FORMATIONS = {f.name:f for f in (
    Formation('heart','peace',3.2,70,71,80,32,heart.evaluate),
    Formation('sine','three',6.0,72,73,82,32,sine.evaluate),
    Formation('spiral','ok',8.0,74,75,84,64,spiral.evaluate),
    Formation('moon','moon',10.0,76,77,86,32,moon.evaluate),
    Formation('helix','helix',6.0,78,79,88,32,helix.evaluate),
    Formation('clock','clock',60.0,92,93,94,1,clock.evaluate,supports_blending=False),
    # One full slow turn per 45 s: ~0.32 m/s per drone at 1x (about 0.08 m/s on the real drone with --scale 0.25).
    Formation('circle','circle',45.0,95,96,97,32,circle.evaluate),
)}
PERIODS = {name:f.period for name,f in FORMATIONS.items()}
TRAJECTORY_IDS = {name:(f.entry_id,f.loop_id) for name,f in FORMATIONS.items()}
BLEND_REQUESTS = {f.blend_id:name for name,f in FORMATIONS.items() if f.supports_blending}
BLENDED_FORMATIONS = tuple(name for name,f in FORMATIONS.items() if f.supports_blending)
SHAPE_GESTURES = {f.gesture:name for name,f in FORMATIONS.items()}
GESTURES_BY_SHAPE = {name:f.gesture for name,f in FORMATIONS.items()}


def min_speed():
    # 0.5x normally. The hardware launcher sets SWARMGESTURE_HARDWARE=1 to allow slow
    # animations the real Crazyflie (0.2 m/s) can follow; the normal simulation is unchanged.
    return .1 if os.environ.get('SWARMGESTURE_HARDWARE')=='1' else .5


def validate_speed(value):
    value=float(value)
    low=min_speed()
    if not math.isfinite(value) or not low<=value<=1.25:
        raise ValueError(f'Animation speed must be between {low:g} and 1.25')
    return value
