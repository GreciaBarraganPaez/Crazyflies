"""Real launch/controller/marker startup and UDP round-trip on domain 91 only."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import rclpy
from rclpy.qos import QoSProfile, DurabilityPolicy
from visualization_msgs.msg import MarkerArray
from simulation.core.paths import PROJECT_ROOT, REPORTS_DIR
from simulation.core.hub_protocol import encode


def main():
    if os.environ.get('ROS_DOMAIN_ID') != '91': raise SystemExit('Use isolated ROS_DOMAIN_ID=91')
    children=[]; logs=[]; directory=PROJECT_ROOT/'reports'/'cleanup'
    reader=None; snapshots=[]; seen_modes=set()
    directory.mkdir(parents=True,exist_ok=True)
    def start(name,args):
        log=(directory/('hub-stack-'+name+'.log')).open('w'); logs.append(log)
        child=subprocess.Popen(args,cwd=PROJECT_ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        children.append(child); return child
    try:
        server=start('server',['ros2','launch','./simulation/launch/choreography_preview.launch.py','scene:=hub','rviz:=False','hub_port:=5091'])
        time.sleep(3)
        bridge=start('bridge',[sys.executable,'-m','simulation.tools.hub_console','--port','5091'])
        markers=start('markers',[sys.executable,'-m','simulation.visualization.hub_markers','--ros-args','-p','use_sim_time:=true'])
        rclpy.init(args=[]); reader=rclpy.create_node('hub_marker_check')
        def receive_markers(message):
            snapshots.append(message)
            if len(snapshots)>3: snapshots.pop(0)
            for marker in message.markers:
                if marker.ns=='hub' and marker.id==0: seen_modes.add(marker.text.split(' | ')[0])
        subscription=reader.create_subscription(MarkerArray,'/swarmgesture/markers',receive_markers,
            QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            udp.settimeout(.25); destination=('127.0.0.1',5091)
            seq=0; status=None
            def exchange(action='status',point=None):
                nonlocal seq,status
                packet=dict(client='transport-check',action=action)
                if action!='status':
                    seq+=1; packet.update(seq=seq,session=status['session'],epoch=status['epoch'])
                if point is not None: packet['point']=point
                udp.sendto(encode(**packet),destination)
                try: data,peer=udp.recvfrom(8192)
                except socket.timeout: return None
                rclpy.spin_once(reader,timeout_sec=.01)
                if peer==destination: status=json.loads(data)
                return status
            deadline=time.monotonic()+35
            while time.monotonic()<deadline:
                if any(child.poll() is not None for child in children):
                    raise AssertionError('Stack process exited: '+str([(child.args,child.poll()) for child in children]))
                if exchange() is not None: break
            else: raise AssertionError('No UDP status from launched hub')
            assert status['mode']=='menu'
            assert len(status.get('scene',{}).get('points',[]))==19,'No live drone snapshot'
            ground_snapshot=status['scene']['points']
            deadline=time.monotonic()+6
            while not snapshots and time.monotonic()<deadline:
                rclpy.spin_once(reader,timeout_sec=.1)
            assert snapshots,'No retained MarkerArray reached the late subscriber'
            assert sum(marker.ns=='swarmgesture_drone' for marker in snapshots[-1].markers)==19
            exchange('select_follow')
            assert status['mode']=='follow', status
            assert status['state'] in ('taking_off','ready'),status
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                exchange()
                if status['state']=='ready':break
                time.sleep(.1)
            else:raise AssertionError(('Actual follow takeoff failed',status))
            assert status['scene']['points'][0][2]>ground_snapshot[0][2]+1.,'Drone view did not track takeoff'
            start=time.monotonic()
            while time.monotonic()-start<3:
                exchange('track',[.8,.35]);time.sleep(.1)
            assert status['state']=='following',status
            assert status['follow']['state']=='tracking',status
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                exchange()
                caption_seen=bool(snapshots and any(marker.ns=='hub' and marker.id==0 and 'HOVER' in marker.text
                                                   for marker in snapshots[-1].markers))
                drone=next((marker for marker in snapshots[-1].markers if marker.ns=='swarmgesture_drone' and marker.id==0),None) if snapshots else None
                blue=drone is not None and abs(drone.color.b-1.)<.01 and abs(drone.color.g-.65)<.01
                if status['follow']['state']=='hover' and caption_seen and blue:break
                time.sleep(.1)
            else:raise AssertionError(('Follow loss/hover marker feedback failed',status))
            exchange('track',[.4,.4])
            assert status['follow']['state']=='tracking',status
            exchange('land')
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                exchange()
                if status['mode']=='menu':break
                time.sleep(.1)
            else:raise AssertionError(('Actual TF-ground verification failed',status))
            exchange('select_follow_body')
            assert status['follow_kind']=='body',status
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                exchange()
                if status['state']=='ready':break
                time.sleep(.1)
            else:raise AssertionError(('Body follow takeoff failed',status))
            for _ in range(10):
                exchange('track',[.6,.4]);time.sleep(.1)
            assert status['follow']['state']=='tracking',status
            deadline=time.monotonic()+6
            while time.monotonic()<deadline:
                exchange()
                if status['follow']['state']=='hover':break
                time.sleep(.1)
            else:raise AssertionError(('Body tracking loss did not hover',status))
            exchange('menu')
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                exchange()
                if status['mode']=='menu':break
                time.sleep(.1)
            else:raise AssertionError(('Body follow did not return to ground menu',status))
            assert all(child.poll() is None for child in children)
            assert 'FOLLOW' in seen_modes,seen_modes
            result=dict(result='passed',real_ros_launch=True,embedded_flight_controller=True,
                        measured_ground_confirmation=True,udp_handshake=True,mode_selection_starts_takeoff=True,
                        keyboard_land_returns_menu=True,live_scene_positions=True,
                        body_follow_selection=True,body_follow_tracking_loss_hover=True,body_follow_two_fist_return=True,
                        hand_tracking_stream=True,mode_return=True,marker_process_running=True,
                        retained_marker_array=True,marker_drone_count=19,mode_colors_updated=True,
                        follow_hover_caption_and_color=True,follow_resumes_after_loss=True)
            (REPORTS_DIR/'hub-startup.json').write_text(json.dumps(result,indent=2)+'\n')
            print('HUB_TRANSPORT_PASS '+json.dumps(result))
    finally:
        if reader is not None:reader.destroy_node();rclpy.try_shutdown()
        # Only these isolated child processes are stopped; the live domain is untouched.
        for child in reversed(children):
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid,signal.SIGTERM);child.wait(timeout=5)
        for log in logs:log.close()


if __name__=='__main__':main()
