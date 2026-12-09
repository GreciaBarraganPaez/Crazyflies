"""Pure metric target for a simulation-only 3D follow exercise."""
import math

OFFSET=2.0
PERSON_SPEED=.35
PERSON_BOUNDS=((-3.5,3.5),(-1.5,3.5),(1.8,4.8))


def destination(point):
    if len(point)!=3 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in point):
        raise ValueError('Expected a finite world-frame destination')
    return tuple(max(low,min(high,v)) for v,(low,high) in zip(point,PERSON_BOUNDS))


class FollowDemo:
    def __init__(self):self.person=None;self.goal=None;self.last_time=None

    def reset(self,drone,now):
        self.person=destination((drone[0],drone[1]+OFFSET,drone[2]))
        self.goal=self.person;self.last_time=now

    def move(self,point):self.goal=destination(point)

    def update(self,drone,now):
        if self.person is None:self.reset(drone,now)
        dt=max(0.,min(.1,now-self.last_time));self.last_time=now
        vector=tuple(b-a for a,b in zip(self.person,self.goal));length=math.sqrt(sum(v*v for v in vector))
        fraction=min(1.,PERSON_SPEED*dt/length) if length else 0.
        person=tuple(a+v*fraction for a,v in zip(self.person,vector))
        # A dragged destination is not a teleporting person. Keep the walking
        # proxy in front of the drone, including room for its finite segments.
        self.person=person[0],min(3.5,max(person[1],drone[1]+1.8)),person[2]
        return (self.person[0],self.person[1]-OFFSET,self.person[2])

    def snapshot(self):
        if self.person is None:return None
        return dict(person=list(self.person),goal=list(self.goal),offset=OFFSET)
