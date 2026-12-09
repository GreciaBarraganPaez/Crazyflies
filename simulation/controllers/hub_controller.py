"""Ground-verified mode selection around the existing, isolated controllers."""
import json
import time
import uuid
from simulation.controllers.play_snake_controller import PlayerController
from simulation.core.hub_protocol import MODES, decode, encode
from simulation.core.static_shapes import DRONES, HOME, validate_geometry
PLAYER_HOME = HOME[:8]


class HubPlayerController(PlayerController):
    HOME_POINTS = PLAYER_HOME


class HubController:
    DRONE_NAMES = DRONES
    HOME_POINTS = HOME
    geometry_checks = staticmethod(validate_geometry)

    def __init__(self, swarm, grid_arrived=None, controllers=None):
        self.swarm = swarm
        self.clock = swarm.timeHelper.time
        self.grid_arrived = grid_arrived
        self.mode = None
        self.follow_kind = 'hand'
        self.returning = False
        self.snake_autostart = False
        self.epoch = 0
        self.session = uuid.uuid4().hex
        self.message = 'Choose 1 formations / 2 Snake / 3 follow'
        self.acks = {}
        self.track_sequence = {}
        self.owner = None
        self.owner_seen = -float('inf')
        self.last_status = -float('inf')
        self.status_publisher = None
        if controllers is None:
            raise ValueError('HubApp must provide the three mode controllers')
        self.controllers = controllers
        for controller in self.controllers.values():
            controller.takeoff_requires_arm=False
            controller.mode_selection_takes_off=True

    @property
    def active(self): return self.controllers[self.mode] if self.mode else None

    @property
    def state(self): return self.active.state if self.active else 'grounded'

    @property
    def armed(self): return bool(self.active and self.active.armed)

    def grounded(self):
        # The old timed landing state alone is not enough to unlock the menu.
        points = tuple((x, y, .04) for x, y, _ in HOME)
        return self.state == 'grounded' and self.grid_arrived is not None and self.grid_arrived.at(points, tolerance=.15)

    def status(self, client=None):
        status = dict(session=self.session, epoch=self.epoch, mode=self.mode or 'menu',
                    phase='returning' if self.returning else 'menu' if self.mode is None else 'active',
                    state=self.state, armed=self.armed, message=self.message,
                    manual_arming=False,
                    mode_selection_takes_off=True,
                    ack=self.acks.get(client, -1))
        if self.mode=='follow':
            status['follow_kind']=self.follow_kind
            feedback=getattr(self.active,'tracking_status',None)
            status['follow']=feedback() if feedback else dict(state='idle',age=None,speed=0.)
        scene=getattr(self,'scene_status',None)
        # The Windows viewer requests this over UDP. Keep the existing ROS
        # status topic small for marker subscribers that do not need positions.
        if scene and client is not None: status['scene']=scene()
        return status

    def process_packet(self, data):
        try: packet = decode(data)
        except (ValueError, TypeError, UnicodeError): return None
        client, action = packet['client'], packet['action']
        if action == 'status': return encode(**self.status(client))
        if packet.get('session') != self.session: return encode(**self.status(client))
        # One enabled camera owns commands; another preview cannot take over a flight.
        now = time.monotonic()
        global_action = action in ('land', 'menu')
        if self.owner not in (None, client) and now-self.owner_seen < 3 and not global_action:
            return encode(**self.status(client))
        if action != 'track' and packet['seq'] <= self.acks.get(client, -1):
            return encode(**self.status(client))
        if packet.get('epoch') != self.epoch: return encode(**self.status(client))
        if len(self.acks) >= 16 and client not in self.acks: return None
        if not global_action: self.owner, self.owner_seen = client, now
        if action == 'track':
            previous = self.track_sequence.get(client, -1)
            if packet['seq'] > previous:
                self.track_sequence[client] = packet['seq']
                if self.mode == 'follow' and self.follow_kind in ('hand','body') and not self.returning:
                    self.active.track(packet['point'], packet['seq'])
        else:
            self.acks[client] = packet['seq']
            self.handle(action)
        return encode(**self.status(client))

    def select(self, mode, follow_kind='hand'):
        if follow_kind not in ('hand','body','demo'):return
        if mode not in MODES or self.mode is not None or self.returning or not self.grounded():
            self.message = 'Mode selection waits for the ground menu'
            return
        self.mode = mode
        self.follow_kind = follow_kind
        self.epoch += 1
        self.active.armed = False
        self.snake_autostart = mode=='snake'
        self.active.arm(quiet=True)
        self.active.handle('one')
        self.message = mode+': taking off; two fists ends the run'
        print(self.message, flush=True)

    def arm(self, now=None):
        if self.active and not self.returning and self.grounded():
            self.active.arm(now)
            self.message = 'Armed: release pose, then show one finger to take off'

    def handle(self, label, now=None):
        if label in ('menu','land'):
            if self.mode is None: return
            self.snake_autostart = False
            self.returning = True
            self.message = 'Landing; wait for verified ground before selecting another mode'
            self.active.land('End run: return to menu', now)
            return
        # Older senders cannot reintroduce the removed gesture commands.
        # Keyboard fallbacks use a separate explicit 'land' action.
        if label in ('palm','fist','arm','one'): return
        if self.returning:
            return
        if label=='select_follow_body':
            self.select('follow','body')
        elif label=='select_follow_demo':
            self.select('follow','demo')
        elif label.startswith('select_'):
            self.select(label.removeprefix('select_'))
        elif self.active:
            self.active.handle(label, now)

    def land(self, reason='Land', now=None):
        if self.active: self.active.land(reason, now)

    def update(self, now=None):
        if self.active: self.active.update(now)
        if self.snake_autostart and not self.returning and self.mode=='snake' and self.state=='ready':
            self.snake_autostart = False
            self.active.handle('peace',now)
            self.message = 'Snake running: point index or thumb; two fists ends the run'
        elif self.mode=='snake' and not self.returning and self.state=='ready':
            self.message = 'Snake at grid: peace restarts; two fists ends the run'
        if self.returning and self.grounded():
            self.active.armed = False
            self.mode = None
            self.returning = False
            self.epoch += 1
            self.message = 'Ground confirmed: choose 1 formations / 2 Snake / 3 follow'
            print(self.message, flush=True)
        wall = time.monotonic()
        if self.status_publisher and wall-self.last_status >= .1:
            from std_msgs.msg import String
            message = String(); message.data = json.dumps(self.status())
            self.status_publisher.publish(message)
            self.last_status = wall

    def keyboard_command(self, command):
        if command in ('menu', 'formations', 'snake', 'follow'):
            self.handle('menu' if command == 'menu' else 'select_'+command)
        elif command == 'status': print(self.status(), flush=True)
        elif self.active and hasattr(self.active, 'keyboard_command'): self.active.keyboard_command(command)
        else: print(self.message, flush=True)


if __name__ == '__main__':
    from simulation.tools.hub_console import main
    main()
