"""Acknowledged commands and fresh status over the existing webcam UDP socket."""
import json
import socket
import time
import uuid
from simulation.core.hub_protocol import encode, VERSION
STATUS_INTERVAL=1/30
DIRECTIONS=frozenset(('left','right','up','down'))


def discover_host(candidates, port, timeout=6.):
    """Read-only handshake handles mirrored WSL loopback and conventional WSL IPs."""
    hosts = tuple(dict.fromkeys(('127.0.0.1', *candidates)))
    deadline = time.monotonic()+timeout
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.settimeout(.2)
        while time.monotonic() < deadline:
            for host in hosts:
                try: udp.sendto(encode(client='hub-discovery', action='status'), (host, port))
                except OSError: continue
            try: data, peer = udp.recvfrom(8192)
            except (TimeoutError, ConnectionResetError): continue
            if peer[0] not in hosts or peer[1] != port: continue
            try: status = json.loads(data)
            except (ValueError, UnicodeError): continue
            if (isinstance(status, dict) and status.get('v') == VERSION and
                    isinstance(status.get('session'), str) and
                    status.get('mode') in ('menu', 'formations', 'snake', 'follow')):
                return peer[0]
    return None


class HubLink:
    def __init__(self, udp, address):
        self.udp, self.address = udp, address
        # Winsock cannot recvfrom() an unbound UDP socket. Reserve a reply
        # port before the first poll, which happens before our first send.
        self.udp.bind(('0.0.0.0', 0))
        self.udp.setblocking(False)
        self.client = uuid.uuid4().hex
        self.sequence = 0
        self.status = None
        self.received = -float('inf')
        self.last_ping = self.last_retry = self.last_track = -float('inf')
        self.pending = None
        self.error = ''

    def fresh(self, now): return self.status is not None and now-self.received < 1.

    def send(self, **packet):
        try: self.udp.sendto(encode(client=self.client, **packet), self.address)
        except OSError as error: self.error = str(error)

    def tick(self, now):
        for _ in range(32):
            try: data, peer = self.udp.recvfrom(8192)
            except (BlockingIOError, ConnectionResetError): break
            if peer != self.address: continue
            try: status = json.loads(data)
            except (ValueError, UnicodeError): continue
            if (not isinstance(status, dict) or status.get('v') != VERSION or
                    status.get('mode') not in ('menu', 'formations', 'snake', 'follow') or
                    not isinstance(status.get('session'), str) or
                    not isinstance(status.get('epoch'), int) or
                    not isinstance(status.get('ack'), int)):
                continue
            if (self.status and status['session'] == self.status['session'] and
                    status['epoch'] < self.status['epoch']): continue
            if self.status and (status['session'],status['epoch'])==(self.status['session'],self.status['epoch']):
                old_scene,new_scene=self.status.get('scene'),status.get('scene')
                previous=old_scene.get('sample') if isinstance(old_scene,dict) else None
                sample=new_scene.get('sample') if isinstance(new_scene,dict) else None
                if isinstance(previous,int) and isinstance(sample,int) and sample<previous:continue
            self.status, self.received = status, now
            if self.pending:
                packet, _ = self.pending
                if (status['ack'] >= packet['seq'] or status['session'] != packet['session'] or
                        status['epoch'] != packet['epoch']):
                    self.pending = None
        if now-self.last_ping >= STATUS_INTERVAL:
            self.send(action='status'); self.last_ping = now
        if self.pending:
            packet, created = self.pending
            if not self.fresh(now):
                self.pending = None; self.error = 'Hub status lost; release and try again'
            elif now-created > 3.:
                self.pending = None; self.error = 'Command not acknowledged; release and try again'
            elif self.fresh(now) and now-self.last_retry >= .15:
                self.send(**packet); self.last_retry = now

    def command(self, action, now):
        if not self.fresh(now): return False
        if self.pending and action not in ('menu', 'land', 'palm'):
            previous=self.pending[0]['action']
            if self.status.get('mode')!='snake' or action not in DIRECTIONS or previous not in DIRECTIONS:return False
            if action==previous:return True
            # Only steering is replaceable: never displace a mode or landing command.
        self.sequence += 1
        packet = dict(action=action, seq=self.sequence, session=self.status['session'], epoch=self.status['epoch'])
        self.pending = (packet, now)
        self.last_retry = now
        self.send(**packet)
        return True

    def track(self, point, now):
        if not self.fresh(now) or now-self.last_track < .1: return
        self.sequence += 1
        self.send(action='track', point=list(point), seq=self.sequence,
                  session=self.status['session'], epoch=self.status['epoch'])
        self.last_track = now

    def disable(self):
        self.pending = None
