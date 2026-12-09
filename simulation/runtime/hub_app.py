"""Host gesture routing alongside the simulator that owns the flight planners."""
import json
import math
import socket
import time
from types import SimpleNamespace
from std_msgs.msg import String
from rclpy.qos import QoSProfile, DurabilityPolicy
from simulation.core.preview_client import create_swarm
from simulation.core.fleet_subset import subset
from simulation.core.static_shapes import DRONES, HOME, minimum_distance
from simulation.controllers import gesture_bridge as bridge
from simulation.controllers.hub_controller import HubController, HubPlayerController
from simulation.controllers.smooth_animation_bridge import SmoothAnimationController
from simulation.controllers.hand_follow_controller import HandFollowController
from simulation.core.follow_demo import FollowDemo


class SimulatorFeedback:
    """Authoritative measured ideal states, invalidated if server ticks stop."""
    def __init__(self, server, names, home, updated):
        self.server, self.names, self.home, self.updated = server, names, home, updated

    def snapshot(self):
        if time.monotonic()-self.updated() > .3: return None
        return tuple(tuple(getattr(self.server.cfs[name].state.position, k) for k in ('x', 'y', 'z')) for name in self.names)

    def at(self, points, tolerance=.2):
        poses = self.snapshot()
        if poses is None or len(poses) != len(points): return False
        if not all(math.isfinite(v) for point in poses for v in point): return False
        return (max(math.dist(a,b) for a,b in zip(poses,points)) <= tolerance and
                (len(poses) == 1 or minimum_distance(poses) >= .52))

    def __call__(self): return self.at(self.home)


class HubApp:
    def __init__(self, server, bind='0.0.0.0', port=5055):
        self.server = server
        self.last_tick = -float('inf')
        self.sample=0
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try: self.socket.bind((bind, port))
        except BaseException:
            self.socket.close(); raise
        self.socket.setblocking(False)
        try:
            print('Geometric preflight (simulation only): '+str(HubController.geometry_checks()),flush=True)
            swarm = create_swarm(server)
            def feedback(names,home): return SimulatorFeedback(server,names,home,lambda:self.last_tick)
            all_feedback = feedback(DRONES,HOME)
            formation = SmoothAnimationController(swarm,all_feedback)
            formation.continuous = formation.use_blends = True
            player = HubPlayerController(subset(swarm,DRONES[:8]),feedback(DRONES[:8],HOME[:8]))
            follower = HandFollowController(subset(swarm,DRONES[:1]),feedback(DRONES[:1],HOME[:1]))
            self.controller = HubController(swarm,all_feedback,dict(formations=formation,snake=player,follow=follower))
            self.demo=FollowDemo();self.demo_epoch=None;self.demo_sequence=0
            from simulation.visualization.follow_target import FollowTargetMarkers
            self.target_markers=FollowTargetMarkers(server,self.move_demo_target)
            self.scene_view = {}
            def scene_status():
                points=all_feedback.snapshot()
                if points is None or any(not math.isfinite(v) for p in points for v in p):return None
                velocities=[[float(getattr(server.cfs[n].state.velocity,k)) for k in ('x','y','z')] for n in DRONES]
                if any(not math.isfinite(v) for p in velocities for v in p):return None
                return dict(points=[[round(v,4) for v in p] for p in points],
                            velocities=[[round(v,4) for v in p] for p in velocities],
                            sample=self.sample,time=server.backend.time(),
                            roles=self.scene_view.get('roles',[]),
                            head=self.scene_view.get('head_id'),
                            target=self.demo.snapshot() if self.demo_active() else None)
            self.controller.scene_status=scene_status
            player.send_command = lambda data:server.receive_scene(SimpleNamespace(data=json.dumps(data)))
            follower.send_command = lambda data:server.receive_follow(SimpleNamespace(data=json.dumps(data)))
            follower.tracking_status = server.follow.status
            scene_event = server.scene_event
            def scene(data):
                if 'roles' in data:self.scene_view=dict(data)
                player.receive_status(SimpleNamespace(data=json.dumps(data))); scene_event(data)
            server.scene_event = scene
            blend_event = server._blend_event
            def blend(state,target,**details):
                formation._receive_blend(SimpleNamespace(data=json.dumps(dict(state=state,target=target,**details))))
                blend_event(state,target,**details)
            server._blend_event = blend
            self.controller.status_publisher = server.create_publisher(String,'/swarmgesture/hub/status',
                QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
            bridge.set_fast_test_timing(True)
            formation._upload_animations(1.)
            print(f'Listening on UDP {bind}:{port} | mode=SIM HUB',flush=True)
        except BaseException:
            self.socket.close(); raise

    def update(self):
        self.last_tick = time.monotonic()
        self.sample+=1
        self.controller.update(self.server.backend.time())
        if self.demo_active():
            cf=self.server.cfs['cf231']
            position=tuple(getattr(cf.state.position,k) for k in ('x','y','z'))
            now=self.server.backend.time()
            if self.demo_epoch!=self.controller.epoch:
                self.demo.reset(position,now);self.demo_epoch=self.controller.epoch
            target=self.demo.update(position,now)
            self.demo_sequence+=1
            self.controller.active.track_3d(target,self.demo_sequence)
            self.target_markers.show(self.demo.snapshot(),now)
        else:self.target_markers.show(None,self.server.backend.time())
        for _ in range(32):
            try: data,peer = self.socket.recvfrom(2048)
            except BlockingIOError: break
            response = self.controller.process_packet(data)
            if response is not None:
                try: self.socket.sendto(response,peer)
                except OSError: pass

    def demo_active(self):
        c=self.controller
        return c.mode=='follow' and c.follow_kind=='demo' and not c.returning and c.state in ('ready','following')

    def move_demo_target(self,point):
        if not self.demo_active():return None
        self.demo.move(point);return self.demo.goal

    def close(self):
        self.target_markers.close()
        self.socket.close()
