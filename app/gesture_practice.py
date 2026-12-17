"""Local gesture exercises. This module has no socket or flight controller."""
from app.hub_input import HubInput


def practice_allowed(status):
    return bool(status and status.get('mode')=='menu' and status.get('phase')=='menu'
                and status.get('state')=='grounded' and status.get('armed') is False)


class GesturePractice:
    contexts=('menu','formations','snake')

    def __init__(self):
        self.active=False;self.context='formations';self.input=HubInput(cooldown=0)
        self.recognized='Show a gesture to begin';self.direction=None

    @property
    def status(self):
        return dict(session='practice',epoch=self.contexts.index(self.context),mode=self.context,
                    phase='menu' if self.context=='menu' else 'active',state='preview',armed=False)

    def start(self,status):
        if not practice_allowed(status):return False
        self.active=True;self.choose('formations');return True

    def choose(self,context):
        if context not in self.contexts:raise ValueError('Unknown practice context')
        self.context=context;self.input=HubInput(cooldown=0)
        self.recognized='Show a gesture to begin';self.direction=None

    def stop(self):
        self.active=False;self.input=HubInput(cooldown=0)

    def guard(self,status):
        if self.active and not practice_allowed(status):self.stop()

    def update(self,label,now,source=None,direction=None):
        if not self.active:return
        event=self.input.update(label,now,self.status,source)
        if event:
            self.recognized={'select_formations':'Formations selected','select_snake':'Snake selected',
                             'select_follow':'Follow selected','menu':'Two-fist exit recognized',
                             'peace':'Heart recognized','three':'Sine recognized','ok':'Spiral recognized',
                             'moon':'Moon recognized','helix':'Helix recognized','circle':'Circle recognized','clock':'Clock recognized'}.get(event,event)
            if self.context=='snake' and event=='peace':self.recognized='Snake restart recognized'
        if self.context=='snake' and direction:
            self.direction=direction;self.recognized='Pointing '+direction.upper()+' recognized'
