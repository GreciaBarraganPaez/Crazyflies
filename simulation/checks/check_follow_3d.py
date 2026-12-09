"""Isolated native 3D following, including real RViz feedback messages."""
import json,math,os,time
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
import rclpy
from rclpy.executors import SingleThreadedExecutor
from ament_index_python.packages import get_package_share_directory
from visualization_msgs.msg import InteractiveMarkerFeedback
from simulation.core.paths import CONFIG_DIR,REPORTS_DIR
from simulation.core.hub_protocol import encode
from simulation.core.static_shapes import DRONES,minimum_distance
from simulation.servers.hub_server import HubServer
from simulation.runtime.hub_app import HubApp
from simulation.visualization.follow_target import TOPIC,NAME


def main():
    if os.environ.get('ROS_DOMAIN_ID')!='92':raise SystemExit('Use isolated ROS_DOMAIN_ID=92')
    share=Path(get_package_share_directory('crazyflie'))
    params=yaml.safe_load((share/'config/server.yaml').read_text())['/crazyflie_server']['ros__parameters']
    params.update(yaml.safe_load((CONFIG_DIR/'crazyflies.yaml').read_text()))
    params['sim'].update(backend='none',controller='none',max_dt=.02)
    params['robot_description']=(Path(get_package_share_directory('crazyflie_description'))/'urdf/crazyflie_description.urdf').read_text()
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'server.yaml';path.write_text(yaml.safe_dump({'/crazyflie_server':{'ros__parameters':params}}))
        rclpy.init(args=['--ros-args','--params-file',str(path),'--log-level','error'])
        server=HubServer();peer=rclpy.create_node('follow_drag_check');executor=SingleThreadedExecutor()
        executor.add_node(server);executor.add_node(peer)
        publisher=peer.create_publisher(InteractiveMarkerFeedback,TOPIC+'/feedback',10)
        try:
            for cf in server.cfs.values():
                cf.setpoint.position.x,cf.setpoint.position.y,cf.setpoint.position.z=map(float,cf.initialPosition)
            server.hub=HubApp(server,bind='127.0.0.1',port=0)
            hub=server.hub.controller;sequence=0;positions=[];separation=100.
            def points():return tuple(tuple(getattr(server.cfs[n].state.position,k) for k in ('x','y','z')) for n in DRONES)
            def tick():
                nonlocal separation
                server._timer_callback()
                p=points()
                assert minimum_distance(p)>=.519
                assert all(abs(q[2])<.16 for q in p[1:])
                if server.hub.demo_active():
                    positions.append(p[0])
                    separation=min(separation,math.dist(p[0],server.hub.demo.person))
                    assert separation>=1.2,('Person clearance',separation)
            def until(predicate,seconds=25.):
                stop=server.backend.time()+seconds
                while server.backend.time()<stop:
                    tick()
                    if predicate():return
                raise AssertionError(hub.status())
            def event(action):
                nonlocal sequence
                sequence+=1
                return json.loads(hub.process_packet(encode(client='3d-check',action=action,seq=sequence,
                    epoch=hub.epoch,session=hub.session)))
            tick();event('select_follow_demo')
            until(lambda:hub.state=='following')
            assert hub.follow_kind=='demo'
            marker=server.hub.target_markers.server.get(NAME)
            assert marker is not None
            assert {c.name for c in marker.controls}>={'move_x','move_y','move_z'}
            for destination in ((2.,1.8,4.3),(-2.,-.8,2.),(1.,3.,3.8)):
                feedback=InteractiveMarkerFeedback();feedback.header.frame_id='world'
                feedback.marker_name=NAME;feedback.client_id='isolated-rviz-client'
                feedback.event_type=InteractiveMarkerFeedback.POSE_UPDATE
                feedback.pose.orientation.w=1.
                feedback.pose.position.x,feedback.pose.position.y,feedback.pose.position.z=destination
                deadline=time.monotonic()+5
                while time.monotonic()<deadline and math.dist(server.hub.demo.goal,destination)>.001:
                    publisher.publish(feedback)
                    executor.spin_once(timeout_sec=.01)
                    tick()
                assert math.dist(server.hub.demo.goal,destination)<.001,'RViz feedback not received'
                for _ in range(1100):tick()
            target=server.follow.target
            hub.process_packet(encode(client='old-camera',action='track',point=[0.,0.],seq=1,epoch=hub.epoch,session=hub.session))
            assert server.follow.target==target,'Camera changed a 3D demo target'
            ranges=[max(p[i] for p in positions)-min(p[i] for p in positions) for i in range(3)]
            assert all(value>1. for value in ranges),ranges
            event('menu');until(lambda:hub.mode is None)
            assert hub.grounded()
            assert server.hub.target_markers.server.get(NAME) is None
            report=dict(result='passed',ros_domain=92,real_interactive_marker_feedback=True,xyz_range_m=ranges,
                        minimum_person_center_distance_m=separation,unused_drones_stayed_grounded=True,
                        camera_packets_ignored=True,two_fist_menu_return=True,markers_removed_on_exit=True)
            (REPORTS_DIR/'follow-3d.json').write_text(json.dumps(report,indent=2)+'\n')
            print('FOLLOW_3D_PASS '+json.dumps(report))
        finally:
            if server.hub:server.hub.close()
            executor.shutdown();peer.destroy_node()
            server.on_shutdown_callback();server.destroy_node();rclpy.try_shutdown()


if __name__=='__main__':main()
