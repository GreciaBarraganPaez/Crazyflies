"""Read-only front/3D view of measured simulator positions; no flight planning."""
import math
import numpy as np
import cv2

ROLE_COLORS={'head':(1.,.72,.08),'body':(.05,.9,.65),'food':(1.,.12,.15),
             'parked':(.2,.3,.42)}


def scene_points(scene):
    if not isinstance(scene,dict):return None
    points=scene.get('points')
    if not isinstance(points,(list,tuple)) or len(points)!=19:return None
    try:
        if any(len(p)!=3 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or
               not math.isfinite(v) or abs(v)>100 for v in p) for p in points):return None
    except TypeError:return None
    return np.asarray(points,dtype=float)


def render_drones(scene, mode, *, size=(580,360), angled=False, animator=None, now=0., follow=None):
    width,height=size
    image=np.full((height,width,3),(25,20,16),dtype=np.uint8)
    points=scene_points(scene)
    if points is None:
        cv2.putText(image,'Waiting for live drone positions',(35,height//2),
                    cv2.FONT_HERSHEY_SIMPLEX,.56,(178,166,152),1,cv2.LINE_AA)
        return image
    # Keep a fixed world frame within each mode: no zooming as the Heart pulses.
    span_x,span_z,center_z=(18.,15.,6.) if mode=='snake' else (11.,7.,2.8)
    scale=min((width-70)/span_x,(height-45)/span_z)
    def project(p):
        x,y,z=p
        if angled:x,z=.86*x+.5*y,z+.22*y-.10*x
        return int(width/2+x*scale),int(height/2-(z-center_z)*scale)
    for x in range(-9,10):
        cv2.line(image,project((x,-3,0)),project((x,3,0)),(44,37,30),1,cv2.LINE_AA)
    for y in range(-3,4):
        cv2.line(image,project((-9,y,0)),project((9,y,0)),(44,37,30),1,cv2.LINE_AA)
    target=scene.get('target')
    if isinstance(target,dict):
        for key in ('person','goal'):
            point=target.get(key)
            if (not isinstance(point,(list,tuple)) or len(point)!=3 or
                not all(isinstance(v,(int,float)) and math.isfinite(v) and abs(v)<100 for v in point)):continue
            x,y=project(point)
            if key=='person':
                cv2.rectangle(image,(x-8,y-11),(x+8,y+11),(190,215,40),-1,cv2.LINE_AA)
                cv2.circle(image,(x,y-17),5,(190,215,40),-1,cv2.LINE_AA)
                cv2.putText(image,'PERSON',(x+13,y),cv2.FONT_HERSHEY_SIMPLEX,.35,(190,215,40),1,cv2.LINE_AA)
            else:cv2.rectangle(image,(x-5,y-5),(x+5,y+5),(230,160,50),1,cv2.LINE_AA)
    colors=animator.update(points,now) if animator is not None else [(0.1,.8,1.)]*19
    for i in sorted(range(19),key=lambda i:-points[i][1]):
        color=colors[i]
        if mode=='snake':
            roles=scene.get('roles',[])
            color=ROLE_COLORS.get(roles[i],(.2,.3,.42)) if isinstance(roles,list) and i<len(roles) else (.2,.3,.42)
        elif mode=='follow':
            color=({'tracking':(.15,1.,.4),'braking':(1.,.55,.08),'hover':(.2,.65,1.)}.get(
                (follow or {}).get('state'),(1.,.7,.08)) if i==0 else (.13,.18,.22))
        elif mode=='menu':color=(.16,.5,.65)
        bgr=tuple(int(255*v) for v in reversed(color))
        x,y=project(points[i]);radius=7 if points[i][2]>.25 else 4
        cv2.circle(image,(x,y),radius+4,tuple(int(v*.2) for v in bgr),-1,cv2.LINE_AA)
        cv2.circle(image,(x,y),radius,bgr,-1,cv2.LINE_AA)
        if mode=='snake' and i==scene.get('head'):
            cv2.circle(image,(x,y),radius+5,(235,235,235),1,cv2.LINE_AA)
    cv2.putText(image,'3D view' if angled else 'Front view',(14,24),
                cv2.FONT_HERSHEY_SIMPLEX,.43,(178,166,152),1,cv2.LINE_AA)
    return image
