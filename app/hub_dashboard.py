"""Read-only presentation of hub state, plus the existing local keyboard controls.

No sockets, gesture decisions or flight commands belong in this module.
The OpenCV renderer also works without a camera for visual layout checks.
"""
import os
from dataclasses import dataclass

from app.control_guide import formation_hints
from app.hub_input import MENU_CHOICES
from simulation.core.follow_status import follow_message, follow_instruction
from simulation.core.formation_registry import SHAPE_GESTURES

CAMERA_TITLE = 'SwarmGesture - simulation gestures'
DASHBOARD_TITLE = 'SwarmGesture - control panel'
MODES = (('formations', '1', 'Formations', '19 drones'),
         ('snake', '2', 'Snake', '8 drones'),
         ('follow', '3', 'Follow', '1 drone'))
GESTURE_NAMES = dict(one='One finger', peace='Peace / two fingers', three='Three fingers',
                     ok='OK sign', moon='Moon pose', helix='Helix pose', circle='Circle pose', clock='Wrist point',
                     menu='Two fists', uncertain='Unclear pose', **{'no hand': 'No hand'})
FLIGHT_LABELS = dict(grounded='Grounded', taking_off='Taking off', ready='Airborne grid',
                     to_grid='Returning to grid', scene_return='Returning to grid',
                     scene_start='Starting game', snake='Playing', to_shape='Forming',
                     showing='Formation', animating='Animating', blending='Switching',
                     blend_pending='Preparing transition', landing='Landing', following='Following')


@dataclass(frozen=True)
class PanelState:
    connected: bool
    enabled: bool
    mode: str
    state: str
    title: str
    detail: str
    gesture: str
    hold_text: str
    progress: float
    hints: tuple
    last_action: str
    notice: str
    calibrating: bool
    can_calibrate: bool
    scene: object = None
    follow: object = None
    follow_choice: bool = False
    follow_target: str = 'hand'
    practice: bool = False
    practice_context: str = 'formations'
    can_practice: bool = False


def hold_feedback(gate, hub_input, status, now, enabled):
    """Display the real gate timer; never start a second recognition timer."""
    if not status or not enabled:
        return 'Sending paused' if status else 'Waiting for connection', 0.
    if status.get('phase') == 'returning': return 'Landing in progress', 0.
    candidate = gate.candidate[0] if gate.candidate else None
    if candidate != 'menu' and status.get('state') == 'taking_off':
        return 'Wait for takeoff to finish', 0.
    allowed = ({'one','peace','three'} if status.get('phase')=='choose_follow' else
               set(MENU_CHOICES) if status.get('mode') == 'menu' else
               set() if status.get('mode') == 'follow' else
               {'peace', 'three', 'ok', 'moon', 'helix', 'circle', 'clock'} if status.get('mode') == 'formations' else {'peace'})
    if candidate != 'menu' and hub_input.blocked:
        return 'Change pose to continue; hands can stay visible', 0.
    if candidate not in allowed | {'menu'} or gate.start is None:
        return 'Show a gesture; Help explains the controls', 0.
    if gate.latched == candidate: return 'Gesture recognized - change pose for another command', 1.
    amount = min(1., max(0., (now-gate.start)/gate.min_hold))
    if now-gate.last_sent < gate.cooldown:
        return 'Brief pause between commands', amount
    return f'Hold {GESTURE_NAMES.get(candidate, candidate)}: {amount:.0%}', amount


def panel_state(status, enabled, hub_input, now, *, label='no hand', hand_count=0,
                tracked=False, last_action='none', custom_labels=(), calibration=None,
                notice='', pending=False, error='', direction=None, practice=None):
    """Only a fresh status (or None) may be supplied by the sender."""
    connected = status is not None
    mode = status.get('mode', 'menu') if connected else 'unknown'
    state = status.get('state', 'unknown') if connected else 'unknown'
    returning = connected and status.get('phase') == 'returning'
    choosing = connected and status.get('phase')=='choose_follow'
    target = status.get('follow_kind','hand') if connected else 'hand'
    if target not in ('hand','body','demo'):target='hand'
    if not connected:
        title, detail = 'Waiting for simulator', 'Mode and flight state are unavailable. Check the simulator terminal.'
    elif returning:
        title, detail = 'Returning and landing', 'Wait for ground confirmation. The menu will open automatically.'
    elif calibration is not None:
        title, detail = 'Calibrate hand range', calibration.hint
    elif choosing:
        title, detail = 'What should the drone follow?', 'Hold 1 Hand, 2 Body, or 3 for the RViz 3D demo. Your choice starts takeoff.'
    elif not enabled:
        title, detail = 'Ready when you are', 'Press E or Enable sending. Then use gestures to choose a mode.' if mode == 'menu' else 'Sending is paused. Existing motion can continue; X ends the run.'
    elif state == 'taking_off':
        title, detail = 'Taking off', 'Wait for the airborne grid. Hold two fists to end the run.'
    elif state in ('to_grid', 'scene_return'):
        title, detail = 'Returning to the grid', 'Wait for the drones to settle, or hold two fists to land.'
    elif mode == 'menu':
        title, detail = 'Choose your mode', f'Hold 1, 2 or 3 fingers for {hub_input.hold:g} seconds. Takeoff starts automatically.'
    elif mode == 'follow':
        title = follow_message(status.get('follow'),target)
        detail = follow_instruction(status, enabled, hand_count, tracked,target)
        if target=='demo':title,detail='3D follow demo','In RViz, use Interact (I) and drag the blue destination along X, Y or Z.'
    elif mode == 'snake':
        title = 'Ready for another game' if state == 'ready' else 'Snake is running'
        detail = 'Show peace to play again, or two fists to land.' if state == 'ready' else 'Point your index finger or thumb up, down, left or right.'
    else:
        title, detail = 'Choose a formation', 'Hold a gesture from the guide. You can switch directly between formations.'
    if mode == 'formations': hints = tuple(formation_hints(custom_labels))
    elif mode == 'snake': hints = ('Point INDEX or THUMB in the desired direction.',
                                  'Hold briefly; diagonal poses keep the current direction.',
                                  'After the game: peace starts another round.')
    elif mode == 'follow': hints = ('Move ONE hand left / right / up / down.',
                                   'Any hand pose works; signs do not trigger commands.',
                                   'No hand or two hands: tracking brakes to hover.')
    else: hints = ('1 finger: formations and animated shapes.', '2 fingers / peace: steer one Snake.',
                  '3 fingers: choose Hand or Body following.', 'Formations / Snake start takeoff automatically.',
                  'Optional Follow range: C calibrates; R resets the range.')
    if target=='body' and mode=='follow':
        hints=('Keep ONE person in view, with shoulders and hips visible.',
               'Move your torso left / right / up / down; hand signs are ignored.',
               'Missing, uncertain or multiple bodies: tracking brakes to hover.')
    if target=='demo':hints=('In RViz select Interact (I), then drag an X/Y/Z arrow on the blue destination box.',
                             'The person moves smoothly there; the drone follows with a 2m world-Y offset.',
                             'Two fists ends the demo and lands. Camera position is ignored.')
    if choosing:hints=('One finger: follow your hand.','Two fingers / peace: follow your body.','Three fingers: 3D RViz target demo.',
                       'Hold the choice steady. Two fists goes back to the menu.')
    hold_text, progress = hold_feedback(hub_input.gate, hub_input, status, now, enabled)
    if mode == 'follow' and target!='demo' and label != 'menu' and enabled and not returning and state in ('ready','following'):
        gesture = ('Body tracked' if target=='body' else 'One hand tracked') if tracked else 'Show ONE '+target
        hold_text, progress = ('Continuous tracking - no gesture hold needed' if tracked else 'Tracking paused'), 0.
    else: gesture = GESTURE_NAMES.get(label, SHAPE_GESTURES.get(label, label).replace('_', ' ').title())
    if mode=='follow' and target=='demo' and label!='menu':
        gesture='RViz controls the target';hold_text,progress='No camera steering in this demo',0.
    if mode == 'snake' and label != 'menu' and direction and enabled and not returning and state == 'snake':
        gesture = 'Pointing '+direction.upper()
        hold_text, progress = 'Hold briefly to steer; opposite turns are ignored', 0.
    if not connected or not enabled or returning:
        progress = 0.
    if calibration is not None:
        hold_text, progress = 'SPACE captures this edge; C cancels', 0.
        hints = (calibration.error or 'Hold one hand steady at the requested edge.',
                 'Press Space for each edge. Sending stays off during calibration.')
    if error: notice = error
    elif pending: notice = 'Waiting for simulator acknowledgement'
    practicing=bool(practice and practice.active)
    if practicing:
        title='Practice: '+practice.context.title()
        detail=practice.recognized
        hold_text,progress=hold_feedback(practice.input.gate,practice.input,practice.status,now,True)
        if practice.context=='formations':hints=tuple(formation_hints(custom_labels))
        elif practice.context=='snake':hints=('Point your INDEX or THUMB left, right, up or down.',)
        gesture=GESTURE_NAMES.get(label,label.title())
        if direction and practice.context=='snake':gesture='Pointing '+direction.upper()
        notice=practice.recognized
    from app.follow_calibration import calibration_allowed
    from app.gesture_practice import practice_allowed
    return PanelState(connected, enabled, mode, state, title, detail, gesture, hold_text,
                      progress, hints, last_action, notice, calibration is not None,
                      calibration_allowed(status), status.get('scene') if status else None,
                      status.get('follow') if status else None, choosing,target,practicing,
                      practice.context if practicing else 'formations',practice_allowed(status))


# BGR palette; all rendering uses logical coordinates, scaled by the native window.
BG, CARD, TEXT, MUTED = (25, 20, 16), (43, 35, 29), (242, 240, 233), (178, 166, 152)
ACCENT, AMBER = (181, 220, 95), (92, 192, 246)
WIDTH, HEIGHT = 1280, 820


def render_panel(view, camera=None, *, page='main', angled=False, animator=None, now=0.):
    import cv2
    import numpy as np
    from app.drone_view import render_drones
    canvas = np.full((HEIGHT, WIDTH, 3), BG, dtype=np.uint8)
    buttons = []

    def text(value, x, y, scale=.54, color=TEXT):
        cv2.putText(canvas, str(value), (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)

    def lines(value, x, y, width=1180, scale=.53):
        rows=[];line=''
        for word in str(value).split():
            trial=(line+' '+word).strip()
            if line and cv2.getTextSize(trial,cv2.FONT_HERSHEY_SIMPLEX,scale,1)[0][0]>width:
                rows.append(line);line=word
            else:line=trial
        rows.append(line)
        for i,row in enumerate(rows[:3]):text(row,x,y+i*24,scale,MUTED)

    def button(caption, bounds, key, active=True, selected=False):
        x,y,right,bottom=bounds
        cv2.rectangle(canvas,(x,y),(right,bottom),CARD,-1)
        if selected:cv2.rectangle(canvas,(x,y),(right,bottom),ACCENT,1)
        text(caption,x+14,y+29,.5,ACCENT if selected else TEXT if active else MUTED)
        if active:buttons.append((bounds,key))

    def camera_tile():
        # Letterbox the entire frame; do not crop a hand near the camera edge.
        tile=np.full((344,596,3),CARD,dtype=np.uint8)
        if camera is not None:
            h,w=camera.shape[:2];factor=min(596/w,344/h)
            small=cv2.resize(camera,(max(1,int(w*factor)),max(1,int(h*factor))))
            dy,dx=(344-small.shape[0])//2,(596-small.shape[1])//2
            tile[dy:dy+small.shape[0],dx:dx+small.shape[1]]=small
        else:cv2.putText(tile,'Camera preview',(180,180),cv2.FONT_HERSHEY_SIMPLEX,.6,MUTED,1,cv2.LINE_AA)
        return tile

    text('SWARMGESTURE',24,39,.76)
    text('SIMULATION',270,38,.44,MUTED)
    for i,(name,key) in enumerate((('Main','m'),('Help','h'),('Details','d'))):
        button(name,(880+i*126,12,998+i*126,56),ord(key),selected=page=={'m':'main','h':'help','d':'details'}[key])
    cv2.line(canvas,(24,68),(1256,68),CARD,1)
    connection='Connected' if view.connected else 'Simulator offline'
    flight=FLIGHT_LABELS.get(view.state,view.state.replace('_',' '))
    text(connection+'  /  '+flight,24,96,.48,ACCENT if view.connected else AMBER)
    text(view.title,24,136,.78)

    if page=='main':
        text('YOUR BODY' if view.follow_target=='body' and view.mode=='follow' else 'YOUR HAND',24,171,.44,MUTED)
        text('DRONES  /  LIVE',660,171,.44,MUTED)
        button('3D' if angled else 'Front',(1140,144,1256,179),ord('v'))
        canvas[184:528,24:620]=camera_tile()
        canvas[184:528,660:1256]=render_drones(view.scene,view.mode,size=(596,344),
            angled=angled,animator=animator,now=now,follow=view.follow,
            physical=0 if os.environ.get('SWARMGESTURE_HARDWARE')=='1' else None)  # cf231
        if view.practice:
            for i,(name,key) in enumerate((('Menu','j'),('Formations','k'),('Snake','l'))):
                button(name,(24+i*418,548,420+i*418,614),ord(key),selected=view.practice_context==name.lower())
            if view.hints:text(view.hints[0],24,634,.43,MUTED)
        elif view.follow_choice:
            for i,(number,name) in enumerate((('1','Hand'),('2','Body'),('3','3D demo'))):
                x=24+i*418
                cv2.rectangle(canvas,(x,548),(x+396,614),CARD,-1)
                text(number+'   '+name,x+18,576,.66,ACCENT)
                text('Hold '+number+' finger'+('s' if number!='1' else ''),x+18,602,.43,MUTED)
        elif view.mode in ('menu','unknown'):
            for i,(mode,number,name,fleet) in enumerate(MODES):
                x=24+i*418
                cv2.rectangle(canvas,(x,548),(x+396,614),CARD,-1)
                text(number,x+16,591,.95,ACCENT)
                text(name,x+62,577,.58)
                text('Hold '+number+' finger'+('s' if number!='1' else ''),x+62,600,.43,MUTED)
        else:
            lines(view.detail,24,565)
            # Keep just one short control reminder on Main; the complete map is in Help.
            hint={'formations':'Peace: Heart   |   Three: Sine   |   OK: Spiral   |   More in Help',
                  'snake':'Point your index finger or thumb in the direction you want.',
                  'follow':'Drag the X/Y/Z destination handles in RViz.' if view.follow_target=='demo' else
                           'Move your body; keep shoulders and hips visible.' if view.follow_target=='body' else
                           'Move one hand in any pose. No hand: hover.'}.get(view.mode,'')
            text(hint,24,605,.53,MUTED)
        text(view.gesture,24,650,.56)
        text(view.hold_text,24,676,.46,ACCENT)
        cv2.rectangle(canvas,(24,689),(1256,695),CARD,-1)
        if view.progress:cv2.rectangle(canvas,(24,689),(24+int(1232*view.progress),695),ACCENT,-1)
        if not view.enabled or not view.connected:lines(view.detail,660,651,width=585,scale=.46)
    elif page=='help':
        text('GET STARTED',24,184,.48,ACCENT)
        for i,line in enumerate(('1. Click Start gestures, then show 1, 2 or 3 fingers.',
                                 '2. Hold steady for 0.7 seconds. In Follow, then choose 1 Hand / 2 Body.',
                                 '3. To finish, hold TWO FISTS for 1.2 seconds. Wait for the ground menu.')):
            text(line,24,220+i*34,.56)
        text('IN THIS MODE',24,352,.48,ACCENT)
        for i,hint in enumerate(view.hints):text(hint,24,390+i*33,.55)
        button('Exit practice [P]' if view.practice else 'Practice gestures [P]',(24,558,350,603),ord('p'),view.practice or view.can_practice)
        lines('Practice starts only from the ground menu and sends no drone commands. '
              'Outside Practice, gestures stay active while Help is open. '
              'Pausing does not land or stop existing animations; End run / X still works.',24,610)
    else:
        text('STATUS AND SETTINGS',24,184,.48,ACCENT)
        canvas[184:528,660:1256]=camera_tile()
        for i,line in enumerate(('Mode: '+view.mode, 'Flight: '+flight,
                                 'Gesture sending: '+('enabled' if view.enabled else 'paused'),
                                 'Detected: '+view.gesture, 'Last gesture: '+view.last_action)):
            lines(line,24,222+i*40,width=580,scale=.54)
        text('HAND RANGE',24,456,.48,ACCENT)
        lines(view.detail if view.calibrating else 'Optional: set a comfortable hand range before starting Follow. '
              'Calibration is available from the grounded menu.',24,492,width=580)
        if view.calibrating:
            for i,hint in enumerate(view.hints):lines(hint,24,550+i*28)
        button('Cancel [C]' if view.calibrating else 'Calibrate [C]',(24,636,240,681),ord('c'),
               view.calibrating or view.can_calibrate)
        button('Capture edge [Space]' if view.calibrating else 'Reset range [R]',(252,636,520,681),
               ord(' ') if view.calibrating else ord('r'),view.calibrating or view.can_calibrate)
        if view.notice:lines(view.notice,24,702,scale=.46)
    cv2.line(canvas,(24,718),(1256,718),CARD,1)
    reminder='Two fists: land and return to menu'
    if view.gesture=='Two fists' and view.progress:reminder+=f'  /  {view.progress:.0%}'
    text('PRACTICE - no drone commands' if view.practice else reminder,24,745,.51,AMBER)
    if page!='details' and view.notice:text(view.notice[:85],640,745,.43,AMBER)
    button('Exit practice [P]' if view.practice else 'Pause gestures [E]' if view.enabled else 'Start gestures [E]',
           (24,762,274,807),ord('p') if view.practice else ord('e'),not view.calibrating)
    button('End run [X]',(290,762,488,807),ord('x'),view.connected)
    button('Quit [Q]',(1100,762,1256,807),ord('q'))
    return canvas,buttons


def render_camera(frame, view, *, hand_count=0, camera_range=None, tracking_point=None):
    import cv2
    h,w=frame.shape[:2]
    if camera_range is not None:
        cv2.rectangle(frame,(int(camera_range.left*w),int(camera_range.top*h)),
                      (min(w-1,int(camera_range.right*w)),min(h-1,int(camera_range.bottom*h))),ACCENT,2)
    if tracking_point is not None:
        cv2.circle(frame,(int(tracking_point[0]*w),int(tracking_point[1]*h)),7,ACCENT,2)
    return frame


class HubDashboard:
    def __init__(self):
        import cv2
        from simulation.visualization.formation_colors import ColorAnimator
        self.buttons=[];self.keys=[];self.page='main';self.angled=True;self.last_target=None;self.last_mode=None
        self.animator=ColorAnimator()
        screen_w,screen_h=1366,768
        import sys
        if sys.platform=='win32':
            import ctypes
            screen_w=ctypes.windll.user32.GetSystemMetrics(0)
            screen_h=ctypes.windll.user32.GetSystemMetrics(1)
        scale=max(.3,min(1.,(screen_h-110)/HEIGHT,(screen_w-40)/WIDTH))
        cv2.namedWindow(DASHBOARD_TITLE,cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(DASHBOARD_TITLE,int(WIDTH*scale),int(HEIGHT*scale))
        cv2.moveWindow(DASHBOARD_TITLE,15,35)
        cv2.setMouseCallback(DASHBOARD_TITLE,self.on_mouse)

    def on_mouse(self,event,x,y,flags,userdata):
        import cv2
        if event!=cv2.EVENT_LBUTTONUP:return
        for (left,top,right,bottom),key in self.buttons:
            if left<=x<=right and top<=y<=bottom:
                self.keys.append(key);break

    def show(self,view,camera=None,now=0.):
        import cv2
        if view.calibrating:self.page='details'
        if view.follow_target=='demo' and self.last_target!='demo':self.angled=True
        if view.mode=='snake' and self.last_mode!='snake':self.angled=False
        self.last_target=view.follow_target
        self.last_mode=view.mode
        frame,self.buttons=render_panel(view,camera,page=self.page,angled=self.angled,animator=self.animator,now=now)
        cv2.imshow(DASHBOARD_TITLE,frame)

    def key(self,keyboard):
        import cv2
        try:
            if cv2.getWindowProperty(DASHBOARD_TITLE,cv2.WND_PROP_VISIBLE)<1:return ord('q')
        except cv2.error:return ord('q')
        key=keyboard if keyboard!=255 else self.keys.pop(0) if self.keys else keyboard
        if key in (ord('h'),ord('H'),ord('d'),ord('D'),ord('m'),ord('M')):
            self.page={'h':'help','d':'details','m':'main'}[chr(key).lower()];return 255
        if key in (ord('v'),ord('V')):
            self.angled=not self.angled;return 255
        return key
