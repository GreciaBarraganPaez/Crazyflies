"""User-facing guide to the existing hub controls and optional custom poses."""
from app.hand_commands import PAIR_COMMANDS
from simulation.core.formation_registry import GESTURES_BY_SHAPE


def formation_hints(custom_labels=()):
    custom = set(custom_labels) & set(GESTURES_BY_SHAPE)
    lines = ['Peace: HEART | Three fingers: SINE | OK: SPIRAL']
    pairs = {command: pair for pair, command in PAIR_COMMANDS.items()}
    for shape in ('moon', 'helix', 'circle'):
        if shape in custom:
            lines.append(f'{shape.upper()}: trained two-hand pose')
        else:
            pose = pairs[GESTURES_BY_SHAPE[shape]][0]
            lines.append(f'Two {pose.upper()} signs: {shape.upper()}')
    lines.append('Point at other wrist: CLOCK')
    if custom:
        lines.append('Custom two-hand poses: '+', '.join(sorted(custom)))
    return lines


def print_control_guide(custom_labels=()):
    print('\nUnified hub gesture map')
    print('Ground menu: hold 1 = start formations; 2 = start Snake; 3 = choose Hand / Body following')
    print('Follow: then hold 1=Hand / 2=Body / 3=RViz 3D demo to take off. Two fists (1.2s): end run / land / menu')
    print('Palm and single fist: no command. No separate arming or takeoff pose.')
    print('Formations:')
    for line in formation_hints(custom_labels):
        print('  '+line)
    print('Snake starts after takeoff; point INDEX or THUMB LEFT / RIGHT / UP / DOWN to steer')
    print('Follow: move ONE hand in ANY pose, or one body; missing tracking brakes to hover')
    print('Help: P starts grounded gesture practice; P exits. No drone commands in Practice.')
    print('Hands can stay visible. E enables sending; X ends/lands; Q quits with a landing request.')
