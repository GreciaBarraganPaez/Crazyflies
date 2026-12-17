"""Resolve recognized poses into one command, independently of detection order.

Unrecognized hands must remain in the input so a partial pair cannot silently
become a single-hand command. Confidence filtering happens before resolution.
"""

SINGLE_POSES = frozenset({'one', 'peace', 'three', 'ok', 'palm', 'fist', 'moon', 'helix', 'clock'})
PAIR_COMMANDS = {('peace', 'peace'): 'moon', ('ok', 'ok'): 'helix', ('three', 'three'): 'circle'}
COMMANDS = SINGLE_POSES | frozenset(PAIR_COMMANDS.values())


def resolve_command(labels):
    labels = tuple(labels)
    if len(labels) == 1:
        return labels[0] if labels[0] in SINGLE_POSES else 'uncertain'
    if len(labels) == 2:
        # Landing takes priority even if the other hand is uncertain.
        if 'palm' in labels:
            return 'palm'
        if labels == ('fist', 'fist'):
            return 'fist'
        return PAIR_COMMANDS.get(tuple(sorted(labels)), 'uncertain')
    return 'no hand' if not labels else 'uncertain'


def select_pair_command(builtin, prediction, confidence, model_labels, threshold=.8):
    """Custom models cover only their trained formations; global commands win."""
    from simulation.core.formation_registry import GESTURES_BY_SHAPE, SHAPE_GESTURES
    if builtin in {'palm', 'fist', 'menu', 'arm'}:
        return builtin
    if prediction in model_labels and prediction in GESTURES_BY_SHAPE and confidence >= threshold:
        return GESTURES_BY_SHAPE[prediction]
    if builtin in SHAPE_GESTURES and SHAPE_GESTURES[builtin] not in model_labels:
        return builtin
    return 'uncertain'


def pair_feedback(prediction, confidence, command, threshold=.8):
    """Explain joint recognition separately from per-hand control predictions."""
    from simulation.core.formation_registry import GESTURES_BY_SHAPE
    joint = ('Two-hand pose: '+str(prediction).upper()+f' ({confidence:.0%})'
             if prediction is not None else 'Two-hand pose: unavailable')
    if command in {'palm', 'fist', 'menu', 'arm'}:
        names = {'palm':'LAND', 'fist':'GRID', 'menu':'LAND / MENU', 'arm':'ARM'}
        return joint, 'Control takes priority: '+names[command]
    if prediction in GESTURES_BY_SHAPE and confidence < threshold:
        return joint, f'Pose confidence below {threshold:.0%}; no custom command yet'
    if prediction == 'unknown':
        return joint, 'Other pose; no custom formation selected'
    if prediction in GESTURES_BY_SHAPE and command == GESTURES_BY_SHAPE[prediction]:
        return joint, 'Hold this joint pose steady to select '+prediction.upper()
    return joint, 'Keep both hands visible and hold the pose steady'
