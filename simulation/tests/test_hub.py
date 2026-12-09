"""Ground locks, replay protection and context-sensitive gestures without ROS."""
import json
import socket
from types import SimpleNamespace
import unittest
from app.hub_input import HubInput, global_pose
from app.hub_link import HubLink, discover_host
from unittest.mock import patch
from simulation.core.hub_protocol import decode, encode
from simulation.controllers.hub_controller import HubController


class Flight:
    def __init__(self): self.state='grounded'; self.armed=False; self.calls=[]
    def arm(self, now=None, quiet=False): self.armed=True; self.calls.append('arm')
    def update(self, now=None): pass
    def handle(self, label, now=None):
        self.calls.append(label)
        if label=='one':self.state='taking_off';self.armed=False
    def land(self, reason='Land', now=None): self.armed=False; self.state='landing'; self.calls.append('land')


class Ground:
    arrived=True
    def at(self, points, tolerance): return self.arrived


class HubTests(unittest.TestCase):
    def test_demo_follow_selection_ignores_camera_targets(self):
        self.hub.process_packet(self.packet('select_follow_demo'))
        self.assertEqual(self.hub.status()['follow_kind'],'demo')
        calls=list(self.hub.active.calls)
        packet=encode(client='camera',action='track',seq=2,point=[.1,.9],session=self.hub.session,epoch=self.hub.epoch)
        self.hub.process_packet(packet)
        self.assertEqual(self.hub.active.calls,calls)
        self.hub.handle('menu');self.assertTrue(self.hub.returning)
    def test_body_follow_uses_the_same_ground_lock_and_takeoff_controller(self):
        self.hub.process_packet(self.packet('select_follow_body'))
        self.assertEqual(self.hub.status()['follow_kind'],'body')
        self.assertEqual(self.hub.active.calls,['arm','one'])
        self.hub.handle('select_follow');self.assertEqual(self.hub.follow_kind,'body')
        self.hub.handle('menu');self.assertTrue(self.hub.returning)
        self.setUp();self.ground.arrived=False
        self.hub.process_packet(self.packet('select_follow_body'))
        self.assertIsNone(self.hub.mode)

    def test_scene_snapshot_is_read_only_status_data(self):
        points=[[float(i),0.,.04] for i in range(19)]
        self.hub.scene_status=lambda:dict(points=points,roles=[],head=None)
        response=json.loads(self.hub.process_packet(encode(client='viewer',action='status')))
        self.assertEqual(response['scene']['points'],points)
        self.assertNotIn('scene',self.hub.status())
        self.assertTrue(all(not flight.calls for flight in self.flights.values()))

    def test_follow_feedback_is_reported_without_changing_lifecycle_state(self):
        self.hub.select('follow')
        self.hub.active.tracking_status=lambda:dict(state='hover',age=1.2,speed=.01)
        status=json.loads(self.hub.process_packet(encode(client='test',action='status')))
        self.assertEqual(status['follow']['state'],'hover')
        self.assertEqual(status['state'],'taking_off')
        self.assertFalse(status['armed'])

    def setUp(self):
        self.flights={mode:Flight() for mode in ('formations','snake','follow')}
        self.ground=Ground()
        self.hub=HubController(SimpleNamespace(timeHelper=SimpleNamespace(time=lambda:0)), self.ground, self.flights)

    def packet(self, action, seq=1, **extra):
        return encode(client='camera', action=action, seq=seq, session=self.hub.session, epoch=self.hub.epoch, **extra)

    def test_selection_takes_off_automatically_once(self):
        self.hub.process_packet(self.packet('select_formations'))
        self.assertEqual(self.hub.mode,'formations')
        self.assertEqual(self.flights['formations'].calls,['arm','one'])
        self.assertEqual(self.hub.state,'taking_off')
        self.assertFalse(self.hub.armed)

    def test_mode_start_requires_verified_ground_and_retries_cannot_take_off_twice(self):
        self.ground.arrived=False
        self.hub.process_packet(self.packet('select_follow',2))
        self.assertIsNone(self.hub.mode)
        self.assertEqual(self.flights['follow'].calls,[])
        self.ground.arrived=True
        packet=self.packet('select_follow',3)
        self.hub.process_packet(packet);self.hub.process_packet(packet)
        self.assertEqual(self.hub.active.calls,['arm','one'])

    def test_airborne_selection_rejected_until_menu_and_measured_ground(self):
        self.hub.select('formations'); flight=self.hub.active; flight.state='showing'
        self.hub.handle('select_snake'); self.assertEqual(self.hub.mode,'formations')
        self.hub.handle('menu'); self.assertTrue(self.hub.returning)
        self.hub.handle('select_snake'); self.assertEqual(self.hub.mode,'formations')
        flight.state='grounded'; self.ground.arrived=False; self.hub.update()
        self.assertEqual(self.hub.mode,'formations')
        self.ground.arrived=True; self.hub.update(); self.assertIsNone(self.hub.mode)
        self.hub.select('snake'); self.assertEqual(self.hub.mode,'snake')

    def test_replayed_command_is_not_executed_twice(self):
        self.hub.select('formations'); packet=self.packet('land',3)
        self.hub.process_packet(packet); self.hub.process_packet(packet)
        self.assertEqual(self.hub.active.calls,['arm','one','land'])
        self.assertEqual(json.loads(self.hub.process_packet(packet))['ack'],3)

    def test_stale_epoch_or_server_session_never_takes_off(self):
        old=self.packet('one'); self.hub.select('formations')
        self.hub.process_packet(old); self.assertEqual(self.hub.active.calls,['arm','one'])
        stale=json.loads(self.packet('one',2)); stale['session']='old-server'
        self.hub.process_packet(json.dumps(stale).encode()); self.assertEqual(self.hub.active.calls,['arm','one'])

    def test_only_active_controller_receives_commands(self):
        self.hub.select('snake'); self.hub.handle('peace')
        self.assertEqual(self.flights['snake'].calls,['arm','one','peace'])
        self.assertEqual(self.flights['formations'].calls,[])

    def test_disabled_hub_gestures_cannot_interrupt_any_mode(self):
        for mode in ('formations','snake','follow'):
            self.setUp();self.hub.select(mode)
            baseline=list(self.hub.active.calls)
            for label in ('palm','fist','arm','one'):self.hub.handle(label)
            self.assertEqual(self.hub.active.calls,baseline)
            self.assertFalse(self.hub.returning)
            self.hub.handle('menu');self.assertTrue(self.hub.returning)

    def test_snake_starts_once_when_takeoff_finishes_and_end_cancels_pending_start(self):
        self.hub.select('snake');self.hub.active.state='ready'
        self.hub.update();self.hub.update()
        self.assertEqual(self.hub.active.calls.count('peace'),1)
        self.setUp();self.hub.select('snake');self.hub.handle('menu')
        self.hub.active.state='ready';self.hub.update()
        self.assertNotIn('peace',self.hub.active.calls)

    def test_invalid_packets_are_ignored(self):
        for payload in (b'one', b'[]', b'{}', b'\xff', b'x'*1025):
            self.assertIsNone(self.hub.process_packet(payload))
        for point in ([0,2], [float('nan'),0], [True,0], [0]):
            packet=dict(v=1,client='camera',action='track',seq=1,point=point)
            with self.assertRaises(ValueError): decode(json.dumps(packet).encode())


class InputTests(unittest.TestCase):
    def setUp(self):
        self.input=HubInput(cooldown=0)
        self.status=dict(session='a',epoch=0,mode='menu',phase='menu')

    def release(self, now):
        self.input.update('no hand',now,self.status)
        self.input.update('no hand',now+.4,self.status)

    def test_finger_selects_only_in_menu(self):
        self.release(0)
        self.assertIsNone(self.input.update('peace',1,self.status))
        self.assertEqual(self.input.update('peace',1.8,self.status),'select_snake')
        self.status.update(mode='snake',phase='active',epoch=1)
        self.assertIsNone(self.input.update('peace',2,self.status))
        self.assertIsNone(self.input.update('peace',4,self.status))
        self.release(5)
        self.input.update('peace',6,self.status)
        self.assertEqual(self.input.update('peace',6.8,self.status),'peace')

    def test_held_selection_cannot_become_takeoff(self):
        self.release(0); self.input.update('one',1,self.status)
        self.assertEqual(self.input.update('one',1.8,self.status),'select_formations')
        self.status.update(mode='formations',phase='active',epoch=1)
        for now in (2,3,4,5): self.assertIsNone(self.input.update('one',now,self.status))
        self.assertTrue(self.input.blocked)

    def test_change_pose_releases_mode_barrier_without_removing_hands(self):
        self.input.update('peace',0,self.status)
        self.assertEqual(self.input.update('peace',.8,self.status),'select_snake')
        self.status.update(mode='snake',phase='active',epoch=1)
        self.assertIsNone(self.input.update('peace',1,self.status))
        self.assertIsNone(self.input.update('one',1.1,self.status))
        self.assertIsNone(self.input.update('one',1.9,self.status))
        self.assertFalse(self.input.blocked)

    def test_two_index_pose_is_no_longer_an_arming_command(self):
        self.input.update('arm',0,self.status)
        self.assertIsNone(self.input.update('arm',2,self.status))

    def test_palm_and_single_fist_emit_no_command_in_any_context(self):
        for mode in ('menu','formations','snake','follow'):
            for label in ('palm','fist'):
                gate=HubInput(cooldown=0)
                status={**self.status,'mode':mode}
                for now in (0,1,2):self.assertIsNone(gate.update(label,now,status))

    def test_one_frame_tracking_flicker_does_not_release_held_selection(self):
        self.input.update('one',0,self.status)
        self.assertEqual(self.input.update('one',.8,self.status),'select_formations')
        self.input.update('uncertain',.9,self.status)
        self.status.update(mode='formations',phase='active',epoch=1)
        self.input.update('uncertain',1,self.status)
        for now in (1.05,1.8,2.8):self.assertIsNone(self.input.update('one',now,self.status))
        self.assertTrue(self.input.blocked)

    def test_two_fists_override_pair_classifier_and_require_longer_hold(self):
        self.assertEqual(global_pose(['fist','fist']),'menu')
        self.assertEqual(global_pose(['one','one']),'arm')
        self.assertIsNone(global_pose(['fist','uncertain']))
        self.input.update('menu',0,self.status)
        self.assertIsNone(self.input.update('menu',.8,self.status))
        self.assertEqual(self.input.update('menu',1.3,self.status),'menu')


class Socket:
    def __init__(self): self.sent=[]; self.received=[]
    def bind(self, address): self.bound=address
    def setblocking(self, flag): pass
    def settimeout(self, timeout): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def sendto(self, data, peer): self.sent.append((json.loads(data),peer))
    def recvfrom(self, size):
        if not self.received: raise BlockingIOError
        return self.received.pop(0)


class LinkTests(unittest.TestCase):
    def test_latest_snake_turn_replaces_pending_turn_without_overwriting_exit(self):
        sock=Socket();link=HubLink(sock,('127.0.0.1',5055))
        link.status=dict(session='a',epoch=1,mode='snake');link.received=0.
        self.assertTrue(link.command('up',.1))
        first=link.pending[0]['seq']
        self.assertTrue(link.command('right',.15))
        self.assertEqual(link.pending[0]['action'],'right')
        self.assertGreater(link.pending[0]['seq'],first)
        count=len(sock.sent)
        self.assertTrue(link.command('right',.16));self.assertEqual(len(sock.sent),count)
        sock.received.append((encode(session='a',epoch=1,mode='snake',ack=first),('127.0.0.1',5055)))
        link.tick(.17)
        self.assertEqual(link.pending[0]['action'],'right')
        self.assertTrue(link.command('menu',.2))
        self.assertFalse(link.command('left',.21))
        self.assertEqual(link.pending[0]['action'],'menu')

    def test_reordered_scene_reply_does_not_move_display_back_in_time(self):
        sock=Socket();peer=('127.0.0.1',5055);link=HubLink(sock,peer)
        for sample in (12,11):
            sock.received.append((encode(session='a',epoch=1,mode='snake',ack=-1,scene={'sample':sample}),peer))
        link.tick(0.)
        self.assertEqual(link.status['scene']['sample'],12)

    def test_status_polling_can_refresh_faster_than_ten_hz(self):
        sock=Socket();link=HubLink(sock,('127.0.0.1',5055))
        for now in (0.,.02,.04,.06,.08):link.tick(now)
        self.assertGreaterEqual(sum(p['action']=='status' for p,_ in sock.sent),3)

    def test_end_run_supersedes_a_pending_selection(self):
        sock=Socket();link=HubLink(sock,('127.0.0.1',5055))
        link.status=dict(session='a',epoch=0);link.received=0
        self.assertTrue(link.command('select_follow',.1))
        self.assertTrue(link.command('land',.2))
        self.assertEqual(link.pending[0]['action'],'land')
        link.tick(.4)
        self.assertEqual([p['action'] for p,_ in sock.sent if p['action']!='status'],
                         ['select_follow','land','land'])

    def test_fresh_windows_socket_can_poll_before_first_send(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            link=HubLink(udp,('127.0.0.1',5055))
            self.assertNotEqual(udp.getsockname()[1],0)
            sent=[]
            # Keep this offline: exercise real Winsock receive, record the send.
            link.send=lambda **packet:sent.append(packet)
            # This first tick crashed with WinError 10022 on an unbound socket.
            link.tick(0.)
            self.assertEqual(sent,[dict(action='status')])

    def test_discovery_selects_verified_loopback_instead_of_first_lan_address(self):
        sock=Socket()
        sock.received.append((encode(session='server',mode='menu'),('127.0.0.1',5055)))
        with patch('app.hub_link.socket.socket',return_value=sock):
            self.assertEqual(discover_host(['192.0.2.1'],5055),'127.0.0.1')
        self.assertTrue(all(packet['action']=='status' for packet,_ in sock.sent))

    def test_retry_ack_and_connection_loss(self):
        sock=Socket(); peer=('127.0.0.1',5055); link=HubLink(sock,peer)
        self.assertFalse(link.command('one',0))
        sock.received.append((encode(session='a',epoch=0,mode='menu',ack=-1),peer))
        link.tick(0); self.assertTrue(link.command('select_follow',.1))
        link.tick(.3); events=[p for p,_ in sock.sent if p['action']=='select_follow']
        self.assertEqual(len(events),2); self.assertEqual(events[0]['seq'],events[1]['seq'])
        sock.received.append((encode(session='a',epoch=1,mode='follow',ack=1),peer))
        link.tick(.4); self.assertIsNone(link.pending)
        self.assertFalse(link.command('one',2))

    def test_disable_discards_unsent_retries(self):
        sock=Socket(); link=HubLink(sock,('127.0.0.1',5055))
        link.status=dict(session='a',epoch=0); link.received=0
        link.command('arm',.1); link.disable(); link.tick(.3)
        self.assertEqual(sum(p['action']=='arm' for p,_ in sock.sent),1)
