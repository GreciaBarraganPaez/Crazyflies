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
        self.last_label = None
        self.last_event_label = None
        self.blocked_label = None
        self.change_label = None
        self.change_since = None
        self.gate = self.new_gate()

    def new_gate(self):
        return StableGestureGate(self.hold, self.cooldown, known=COMMANDS | {'menu', 'arm'})

    def update(self, label, now, status, source=None):
        choosing=status.get('phase')=='choose_follow'
        if status.get('mode')=='follow' and not choosing and label!='menu':label='uncertain'
        if label in ('palm','fist','arm'):
            label='uncertain'
        context = (status.get('session'), status.get('epoch'))
        if context != self.context:
            previous = self.context
            self.context = context
            self.blocked_label = self.last_event_label or self.last_label
            self.blocked = previous is not None and self.blocked_label not in (None,'no hand','uncertain','invalid hand')
            self.change_label = self.change_since = None
            self.gate = self.new_gate()
        self.last_label = label
        # Two index fingers remain a reserved non-formation pose, but no longer
        # add a separate arming step in the hub.
        if label == 'arm' and not status.get('manual_arming',False):
            self.gate.accept('uncertain',now)
            return None
        # Two fists can always end a run, including during a context barrier.
        if self.blocked and label != 'menu':
            if label != self.blocked_label:
                if label != self.change_label:
                    self.change_label,self.change_since=label,now
                if now-self.change_since<.2:
                    self.gate.accept(label,now,source=source)
                    return None
                self.blocked = False
            else:
                self.change_label = self.change_since = None
                self.gate.accept('uncertain', now)
                return None
        self.gate.min_hold = 1.2 if label == 'menu' else 1.0 if label == 'arm' else self.hold
        event = self.gate.accept(label, now, source=source)
        if event is None: return None
        self.last_event_label = label
        if event == 'menu': return event
        if choosing:return {'one':'select_follow','peace':'select_follow_body','three':'select_follow_demo'}.get(event)
        if status.get('phase') == 'returning': return None
        if status.get('mode') == 'menu': return MENU_CHOICES.get(event)
        if event=='one':return None
        return event
