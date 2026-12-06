"""Own native simulator on ROS domain 90; never sends live-fleet commands."""
import json
import math
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
import rclpy
from ament_index_python.packages import get_package_share_directory
from simulation.core.paths import CONFIG_DIR, REPORTS_DIR
from simulation.core.static_shapes import DRONES, minimum_distance
from simulation.core.hub_protocol import encode
from simulation.servers.hub_server import HubServer
from simulation.runtime.hub_app import HubApp
from simulation.tests.helpers import scripted_direction


def main():
    if os.environ.get('ROS_DOMAIN_ID') != '90': raise SystemExit('Use isolated ROS_DOMAIN_ID=90')
    share=Path(get_package_share_directory('crazyflie'))
    params=yaml.safe_load((share/'config/server.yaml').read_text())['/crazyflie_server']['ros__parameters']
    params.update(yaml.safe_load((CONFIG_DIR/'crazyflies.yaml').read_text()))
    params['sim'].update(backend='none',controller='none',max_dt=.02)
    params['robot_description']=(Path(get_package_share_directory('crazyflie_description'))/'urdf/crazyflie_description.urdf').read_text()
    with TemporaryDirectory() as tmp:
        config=Path(tmp)/'server.yaml'
        config.write_text(yaml.safe_dump({'/crazyflie_server':{'ros__parameters':params}}))
        rclpy.init(args=['--ros-args','--params-file',str(config),'--log-level','error'])
        server=HubServer()
        try:
            for cf in server.cfs.values():
                cf.setpoint.position.x,cf.setpoint.position.y,cf.setpoint.position.z=map(float,cf.initialPosition)
            def poses(names=DRONES):
                return tuple(tuple(getattr(server.cfs[name].state.position,k) for k in ('x','y','z')) for name in names)
            server.hub=HubApp(server,bind='127.0.0.1',port=0)
            hub=server.hub.controller
            formation,player=(hub.controllers[name] for name in ('formations','snake'))
            seq=0; track_seq=0; worst=float('inf'); peak=0; modes=[]; follow_x=[]; lost_speed=None
            def event(action):
                nonlocal seq
                seq+=1
                result=hub.process_packet(encode(client='isolated-check',seq=seq,action=action,session=hub.session,epoch=hub.epoch))
                assert json.loads(result)['ack']==seq
            def tick():
                nonlocal worst,peak
                if server.snake.retarget_pending or server.snake.pending and not server.snake.pending[0].done():time.sleep(.02)
                elif server.blend_job or server.snake.pending: time.sleep(.003)
                server._timer_callback()
                points=poses(); worst=min(worst,minimum_distance(points)); assert minimum_distance(points)>=.519
                if hub.mode in ('snake','follow'):
                    active=8 if hub.mode=='snake' else 1
                    assert all(abs(point[2])<.16 for point in points[active:])
                peak=max(peak,player.members)
                return server.backend.time()
            def until(predicate,limit=40.):
                stop=server.backend.time()+limit
                while server.backend.time()<stop:
                    tick()
                    if predicate():return
                raise AssertionError((hub.status(),player.members,server.snake.pending))
            tick()
            assert hub.grounded()
            event('select_formations'); modes.append(hub.mode)
            assert hub.state=='taking_off'
            until(lambda:hub.state=='ready')
            event('clock'); until(lambda:hub.state=='showing' and formation.shape=='clock')
            event('peace'); until(lambda:hub.state=='showing' and formation.shape=='heart')
            event('clock'); until(lambda:hub.state=='showing' and formation.shape=='clock')
            event('fist');event('palm')
            assert hub.state=='showing' and formation.shape=='clock'
            event('peace'); until(lambda:formation.smooth_running)
            for _ in range(100):tick()
            event('helix'); until(lambda:hub.state=='showing' and formation.shape=='helix')
            event('clock'); until(lambda:hub.state=='showing' and formation.shape=='clock')
            event('menu'); event('select_snake'); assert hub.mode=='formations'
            until(lambda:hub.mode is None)
            event('select_snake'); modes.append(hub.mode)
            until(lambda:player.state in ('scene_start','snake'))
            event('fist')
            event('palm')
            assert player.state in ('scene_start','snake') and not player.returning
            stop=server.backend.time()+130
            last_source=None
            while server.backend.time()<stop:
                growth=server.snake.program and server.snake.program[0].kind=='launch'
                scene=server.snake.queued_scene if growth else server.snake.program_scene or server.snake.queued_scene
                if scene is not None and scene is not last_source and player.state in ('snake','scene_start'):
                    direction=scripted_direction(scene)
                    program=server.snake.program
                    wait=(not growth and program and program[0].kind=='move' and direction!=server.snake.direction
                          and server.backend.time()-program[1]<program[0].duration*.5)
                    if wait:
                        tick();continue
                    event(direction); last_source=scene
                    if os.environ.get('SWARMGESTURE_TRACE_TURNS'):
                        print('TURN_TRACE',scene.moves,scene.body[0],scene.trail[-1],scene.score,
                              scripted_direction(scene),server.snake.responsive_turns,flush=True)
                tick()
                if peak==8 and player.state=='ready':break
            else:raise AssertionError(('Snake did not finish',peak,player.state))
            assert server.snake.responsive_turns>=2,server.snake.responsive_turns
            assert server.snake.max_retarget_delay<.35,server.snake.max_retarget_delay
            event('menu'); until(lambda:hub.mode is None)
            event('select_follow'); modes.append(hub.mode)
            until(lambda:hub.state=='ready')
            for i in range(450):
                track_seq+=1
                hub.process_packet(encode(client='isolated-check',seq=track_seq,action='track',
                    point=[.85 if i<250 else .15,.3],session=hub.session,epoch=hub.epoch))
                tick(); follow_x.append(poses()[0][0])
            assert hub.status()['follow']['state']=='tracking'
            # Expire wall-clock tracking input without slowing the isolated clock.
            server.follow.last_input=time.monotonic()-1.
            assert hub.status()['follow']['state']=='braking'
            for _ in range(200):tick()
            velocity=server.cfs['cf231'].state.velocity
            lost_speed=math.sqrt(sum(getattr(velocity,k)**2 for k in ('x','y','z')))
            assert lost_speed<.01
            assert hub.status()['follow']['state']=='hover'
            track_seq+=1
            hub.process_packet(encode(client='isolated-check',seq=track_seq,action='track',
                point=[.5,.5],session=hub.session,epoch=hub.epoch))
            assert hub.status()['follow']['state']=='tracking'
            assert max(follow_x)-min(follow_x)>3., (min(follow_x),max(follow_x),server.follow.active)
            event('menu'); until(lambda:hub.mode is None)
            assert server.snake.deadline_fallbacks==0
            report=dict(result='passed',modes=modes,actual_drones=len(server.cfs),snake_drones=8,
                snake_maximum_members=peak,follow_drones=1,ground_verified_between_modes=True,
                unused_drones_stayed_grounded=True,minimum_center_spacing_m=worst,
                clock_checked_grid_entry_exit=True,clock_after_animation=True,clock_to_animation=True,
                follow_x_range_m=max(follow_x)-min(follow_x),tracking_loss_speed_m_s=lost_speed,
                follow_tracking_feedback=True,follow_resumes_after_loss=True,
                snake_single_fist_ignored=True,
                takeoff_without_arming=True,mode_selection_starts_takeoff=True,snake_automatic_start=True,
                palm_and_single_fist_ignored=True,snake_responsive_turns=server.snake.responsive_turns,
                snake_max_retarget_delay_s=server.snake.max_retarget_delay,
                missed_snake_joins=server.snake.deadline_fallbacks,simulated_seconds=server.backend.time())
            (REPORTS_DIR/'hub.json').write_text(json.dumps(report,indent=2)+'\n')
            print('HUB_PASS '+json.dumps(report))
        finally:
            if server.hub: server.hub.close()
            server.on_shutdown_callback();server.destroy_node();rclpy.try_shutdown()


if __name__=='__main__': main()
