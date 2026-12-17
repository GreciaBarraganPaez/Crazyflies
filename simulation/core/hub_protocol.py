"""Small, versioned UDP envelope for the gesture hub (simulation only)."""
import json
import math

VERSION = 1
MODES = ('formations', 'snake', 'follow')
EVENTS = frozenset({'menu', 'land', 'arm', 'one', 'peace', 'three', 'ok', 'moon',
                    'helix', 'clock', 'circle', 'fist', 'palm', 'left', 'right', 'up', 'down',
                    'select_formations', 'select_snake', 'select_follow', 'select_follow_body','select_follow_demo'})


def decode(data):
    if len(data) > 1024:
        raise ValueError('Packet too large')
    packet = json.loads(data)
    if not isinstance(packet, dict) or packet.get('v') != VERSION:
        raise ValueError('Unknown hub protocol')
    action = packet.get('action')
    if action not in EVENTS | {'status', 'track'}:
        raise ValueError('Unknown hub action')
    client = packet.get('client')
    if not isinstance(client, str) or not 1 <= len(client) <= 64:
        raise ValueError('Missing client identity')
    if action != 'status':
        seq = packet.get('seq')
        if isinstance(seq, bool) or not isinstance(seq, int) or not 0 <= seq < 2**53:
            raise ValueError('Invalid sequence')
    if action == 'track':
        point = packet.get('point')
        if (not isinstance(point, list) or len(point) != 2 or
                any(isinstance(x, bool) or not isinstance(x, (int, float)) or
                    not math.isfinite(x) or not 0 <= x <= 1 for x in point)):
            raise ValueError('Expected normalized camera coordinates')
    return packet


def encode(**packet):
    return json.dumps(dict(v=VERSION, **packet), allow_nan=False).encode('ascii')
