"""Guided capture steps and timing, independent of camera and classifier code."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CaptureStep:
    label: str
    hint: str
    samples: int = 30


class CapturePlan:
    def __init__(self, formation='heart', interval=.4, unknown_only=False):
        pose = 'Make a heart with BOTH hands' if formation == 'heart' else f'Hold your chosen TWO-hand {formation} pose'
        self.steps = (
            CaptureStep(formation, pose+'; vary the angle slightly'),
            CaptureStep(formation, 'Same pose; move nearer/farther and left/right'),
            CaptureStep('unknown', 'Other poses: two fists, two index fingers, palms'),
            CaptureStep('unknown', 'Other poses: two peace signs and two OK signs'),
            CaptureStep('unknown', 'Near misses and transitions; keep BOTH hands visible'),
        )
        if unknown_only:
            self.steps = (
                CaptureStep('unknown', 'OTHER poses only: palms, fists, index fingers; DO NOT make Heart'),
                CaptureStep('unknown', 'Two peace signs and two OK signs; DO NOT make Heart'),
                CaptureStep('unknown', 'Relax/open hands and keep them separate; DO NOT make Heart'),
            )
        self.interval = interval
        self.index = 0
        self.counts = [0]*len(self.steps)
        self.recording = False
        self.ready_at = self.last_capture = -float('inf')

    @property
    def done(self): return self.index == len(self.steps)

    @property
    def step(self): return None if self.done else self.steps[self.index]

    @property
    def complete(self): return self.done or self.counts[self.index] >= self.step.samples

    def toggle(self, now):
        if self.complete: return
        self.recording = not self.recording
        if self.recording: self.ready_at = now+3.

    def accept(self, now, valid):
        if self.complete or not self.recording or not valid or now < self.ready_at:
            return None
        if now-self.last_capture < self.interval: return None
        label = self.step.label
        self.counts[self.index] += 1
        self.last_capture = now
        if self.complete: self.recording = False
        return label

    def advance(self):
        if self.done or not self.complete: return False
        self.index += 1
        self.recording = False
        return True
