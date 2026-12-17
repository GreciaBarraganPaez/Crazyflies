"""Slowly rotating circle: the drones sit evenly on one circle and all travel along it.

The circle stands in the vertical X-Z plane (y=0) like the other silhouettes. Every drone
moves at the same angular rate, so the whole ring turns together and stays evenly spaced.
"""
import math

CENTER_Z=3.5
RADIUS=2.3


def geometry(count=19):
    return tuple((RADIUS*math.cos(math.pi/2+2*math.pi*i/count),0.,
                  CENTER_Z+RADIUS*math.sin(math.pi/2+2*math.pi*i/count)) for i in range(count))


def evaluate(point,phase,velocity,acceleration):
    x,y,z=point
    angle=math.atan2(z-CENTER_Z,x)+phase
    c,s=math.cos(angle),math.sin(angle)
    return ((RADIUS*c,y,CENTER_Z+RADIUS*s),
            (-RADIUS*s*velocity,0.,RADIUS*c*velocity),
            (-RADIUS*c*velocity**2-RADIUS*s*acceleration,0.,
             -RADIUS*s*velocity**2+RADIUS*c*acceleration))
