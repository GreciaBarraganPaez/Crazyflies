"""Follow telemetry shared by the runtime, camera and RViz caption."""
TRACKING_TIMEOUT = .6


def tracking_state(active, age, speed):
    if not active:return 'idle'
    if age < TRACKING_TIMEOUT:return 'tracking'
    return 'braking' if speed>.03 else 'hover'


def follow_message(data):
    state=data.get('state') if isinstance(data,dict) else None
    return {'tracking':'TRACKING - following hand',
            'braking':'HAND LOST - slowing to hover',
            'hover':'HOVER - show one hand to resume',
            'idle':'READY - show one hand in any pose'}.get(state,'Waiting for follow status')


def follow_instruction(status, enabled, hand_count, hand_tracked):
    if not enabled:return 'Press E to enable sending'
    if status.get('phase')=='returning':return 'Returning to menu; wait for landing'
    state=status.get('state')
    if state=='grounded':
        return 'Waiting for mode-start takeoff; two fists ends the run'
    if state=='taking_off':return 'Taking off - wait for the airborne grid'
    if state in ('ready','following'):
        if hand_count!=1:return 'Show ONE hand in any pose; keep your other hand out of view'
        if not hand_tracked:return 'Move one hand clearly into view; two fists ends the run'
        return 'Move your hand left/right/up/down - pose is ignored'
    return 'Wait for grid return / landing to finish'
