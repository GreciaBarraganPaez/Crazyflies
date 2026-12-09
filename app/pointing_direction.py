"""Cardinal index-finger pointing in the mirrored camera, independent of location."""
import math


def _pointing_vector(hands):
    if len(hands)!=1 or len(hands[0])!=21:return None
    hand=hands[0]
    try:
        points=[(float(p.x),float(p.y)) for p in hand]
        if not all(math.isfinite(v) for p in points for v in p):return None
        def distance(a,b):return math.dist(points[a],points[b])
        scale=distance(0,9)
        if scale<1e-5:return None
        # A long, straight index with the other three fingers folded.
        if distance(0,8)<1.5*scale or max(distance(0,i) for i in (12,16,20))>1.5*scale:return None
        a=tuple(points[5][i]-points[6][i] for i in (0,1))
        b=tuple(points[8][i]-points[6][i] for i in (0,1))
        length=math.hypot(*a)*math.hypot(*b)
        if length<1e-8 or sum(x*y for x,y in zip(a,b))/length>-.85:return None
        dx=-(points[8][0]-points[5][0])  # displayed image is mirrored
        dy=-(points[8][1]-points[5][1])
        if max(abs(dx),abs(dy))<.5*scale:return None
        return dx,dy
    except (ValueError,TypeError,AttributeError):return None


def is_pointing(hands):return _pointing_vector(hands) is not None


def _thumb_vector(hands):
    if len(hands)!=1 or len(hands[0])!=21:return None
    try:
        points=[(float(p.x),float(p.y)) for p in hands[0]]
        if not all(math.isfinite(v) for p in points for v in p):return None
        def distance(a,b):return math.dist(points[a],points[b])
        scale=distance(0,9)
        if scale<1e-5:return None
        # All four fingers folded, thumb straight and clearly away from the fist.
        if max(distance(0,i) for i in (8,12,16,20))>1.65*scale:return None
        if distance(4,5)<1.1*scale or distance(4,2)<.65*scale:return None
        a=tuple(points[2][i]-points[3][i] for i in (0,1))
        b=tuple(points[4][i]-points[3][i] for i in (0,1))
        length=math.hypot(*a)*math.hypot(*b)
        if length<1e-8 or sum(x*y for x,y in zip(a,b))/length>-.8:return None
        dx=-(points[4][0]-points[2][0]);dy=-(points[4][1]-points[2][1])
        if max(abs(dx),abs(dy))<.5*scale:return None
        return dx,dy
    except (ValueError,TypeError,AttributeError):return None


def snake_pointer_kind(hands):
    if is_pointing(hands):return 'index'
    if _thumb_vector(hands) is not None:return 'thumb'
    return None


def menu_pose(hands,label):
    # A steering thumb held after ending Snake is not the one-index mode choice.
    return 'uncertain' if snake_pointer_kind(hands)=='thumb' else label


def pointing_direction(hands):
    vector=_pointing_vector(hands) or _thumb_vector(hands)
    if vector is None:return None
    dx,dy=vector
    if max(abs(dx),abs(dy))<1.4*min(abs(dx),abs(dy)):return None
    return ('right' if dx>0 else 'left') if abs(dx)>abs(dy) else ('up' if dy>0 else 'down')


def snake_pose(hands,label,ignore_single_fist=False):
    """Use the whole pointing geometry before the orientation-sensitive SVM.

    This is Snake-only. Two-hand global controls keep their normal priority.
    A real palm cannot satisfy the folded-other-fingers pointing check.
    """
    if len(hands)!=1:return label
    if is_pointing(hands):return 'one'
    # Steering only: a thumb must never become the one-finger takeoff gesture.
    if _thumb_vector(hands) is not None:return 'uncertain'
    if ignore_single_fist and label=='fist':return 'uncertain'
    return label


class PointingSteering:
    def __init__(self,hold=.1,repeat=.15,loss_grace=.08):
        self.hold,self.repeat=hold,repeat
        self.loss_grace=loss_grace;self.missing_since=None;self.samples=0
        self.direction=None;self.since=0.;self.last_sent=-float('inf')

    def update(self,direction,now,enabled=True):
        if not enabled:
            self.direction=None;self.samples=0;self.missing_since=None
            return None
        if direction not in ('left','right','up','down'):
            if self.missing_since is None:self.missing_since=now
            if now-self.missing_since>self.loss_grace:self.direction=None;self.samples=0
            return None
        if self.missing_since is not None and now-self.missing_since>self.loss_grace:
            self.direction=None;self.samples=0
        self.missing_since=None
        if direction!=self.direction:
            self.direction=direction;self.since=now;self.last_sent=-float('inf');self.samples=0
        self.samples+=1
        if self.samples>=2 and now-self.since>=self.hold and now-self.last_sent>=self.repeat:
            self.last_sent=now;return direction
        return None
