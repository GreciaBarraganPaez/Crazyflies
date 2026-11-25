"""Context-sensitive gesture meanings and release barriers for the hub."""
from app.gesture_gate import StableGestureGate
from app.hand_commands import COMMANDS

MENU_CHOICES = {'one': 'select_formations', 'peace': 'select_snake', 'three': 'select_follow'}


def global_pose(poses):
    poses = tuple(poses)
    if poses == ('fist', 'fist'): return 'menu'
    if poses == ('one', 'one'): return 'arm'
    return None


class HubInput:
    def __init__(self, hold=.7, cooldown=1.5):
        self.hold, self.cooldown = hold, cooldown
        self.context = None
        self.blocked = True
        self.neutral_since = None
        self.gate = self.new_gate()

    def new_gate(self):
        return StableGestureGate(self.hold, self.cooldown, known=COMMANDS | {'menu', 'arm'})

    def update(self, label, now, status, source=None):
        context = (status.get('session'), status.get('epoch'))
        if context != self.context:
            self.context = context
            self.blocked = True
            self.neutral_since = None
            self.gate = self.new_gate()
        # A landing/menu request is always allowed, including during a release barrier.
        if self.blocked and label not in ('menu', 'palm'):
            if label in ('no hand', 'uncertain', 'invalid hand'):
                if self.neutral_since is None: self.neutral_since = now
                if now-self.neutral_since >= .35:
                    self.blocked = False
            else: self.neutral_since = None
            self.gate.accept('uncertain', now)
            return None
        self.gate.min_hold = 1.2 if label == 'menu' else 1.0 if label == 'arm' else self.hold
        event = self.gate.accept(label, now, source=source)
        if event is None: return None
        if event in ('menu', 'palm'): return event
        if status.get('phase') == 'returning': return None
        if status.get('mode') == 'menu': return MENU_CHOICES.get(event)
        return event
