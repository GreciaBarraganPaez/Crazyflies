"""Grounded, local Follow submenu; the server still verifies every takeoff."""
from app.gesture_practice import practice_allowed


class FollowSelection:
    def __init__(self):self.context=None

    @property
    def active(self):return self.context is not None

    def open(self,status):
        if not practice_allowed(status):return False
        self.context=(status['session'],status['epoch']);return True

    def stop(self):self.context=None

    def guard(self,status):
        if self.active and (not practice_allowed(status) or self.context!=(status.get('session'),status.get('epoch'))):self.stop()

    def status(self,real):
        return dict(real,session=real['session']+':follow-choice',mode='follow',phase='choose_follow',follow_kind=None)
