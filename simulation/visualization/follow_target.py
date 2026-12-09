"""RViz destination handles and a separate, smoothly moving person proxy."""
import math
from geometry_msgs.msg import Pose
from visualization_msgs.msg import Marker,MarkerArray,InteractiveMarker,InteractiveMarkerControl,InteractiveMarkerFeedback
from interactive_markers.interactive_marker_server import InteractiveMarkerServer

TOPIC='/swarmgesture/follow_target'
NAME='follow_destination'


class FollowTargetMarkers:
    def __init__(self,node,on_destination):
        from rclpy.qos import QoSProfile,DurabilityPolicy
        self.node=node;self.on_destination=on_destination;self.active=False;self.last_publish=-float('inf')
        self.server=InteractiveMarkerServer(node,TOPIC)
        self.publisher=node.create_publisher(MarkerArray,TOPIC+'/person',
            QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))

    @staticmethod
    def pose(point):
        pose=Pose();pose.orientation.w=1.
        pose.position.x,pose.position.y,pose.position.z=map(float,point)
        return pose

    def show(self,snapshot,now):
        if snapshot is None:
            if self.active:
                self.server.erase(NAME);self.server.applyChanges()
                array=MarkerArray()
                for index in range(3):
                    marker=Marker();marker.header.frame_id='world';marker.ns='follow_person';marker.id=index;marker.action=Marker.DELETE
                    array.markers.append(marker)
                self.publisher.publish(array);self.active=False
            return
        if not self.active:
            marker=InteractiveMarker();marker.header.frame_id='world';marker.name=NAME
            marker.description='Drag X/Y/Z: person destination';marker.scale=1.1
            marker.pose=self.pose(snapshot['goal'])
            visible=InteractiveMarkerControl();visible.always_visible=True
            cube=Marker();cube.type=Marker.CUBE;cube.pose.orientation.w=1.
            cube.scale.x=cube.scale.y=cube.scale.z=.22
            cube.color.r=.2;cube.color.g=.65;cube.color.b=1.;cube.color.a=.7
            visible.markers.append(cube);marker.controls.append(visible)
            for name,axis in (('move_x','x'),('move_y','z'),('move_z','y')):
                control=InteractiveMarkerControl();control.name=name
                control.interaction_mode=InteractiveMarkerControl.MOVE_AXIS
                control.orientation.w=math.sqrt(.5);setattr(control.orientation,axis,math.sqrt(.5))
                marker.controls.append(control)
            self.server.insert(marker,feedback_callback=self.feedback)
            self.server.applyChanges();self.active=True
        if now-self.last_publish<.05:return
        self.last_publish=now
        array=MarkerArray()
        for index,kind in enumerate((Marker.CUBE,Marker.SPHERE,Marker.TEXT_VIEW_FACING)):
            marker=Marker();marker.header.frame_id='world';marker.ns='follow_person';marker.id=index
            marker.type=kind;marker.action=Marker.ADD;marker.pose=self.pose(snapshot['person'])
            marker.color.r=.15;marker.color.g=.85;marker.color.b=.75;marker.color.a=1.
            if index==0:
                marker.scale.x=.45;marker.scale.y=.35;marker.scale.z=.65
            elif index==1:
                marker.pose.position.z+=.52
                marker.scale.x=marker.scale.y=marker.scale.z=.3
            else:
                marker.pose.position.z+=.85;marker.scale.z=.2
                marker.text='PERSON / 2m follow offset'
            array.markers.append(marker)
        self.publisher.publish(array)

    def feedback(self,feedback):
        if (not self.active or feedback.marker_name!=NAME or feedback.header.frame_id!='world' or
            feedback.event_type not in (InteractiveMarkerFeedback.POSE_UPDATE,InteractiveMarkerFeedback.MOUSE_UP)):return
        p=feedback.pose.position
        try:point=self.on_destination((p.x,p.y,p.z))
        except (ValueError,TypeError):return
        if point is not None:
            self.server.setPose(NAME,self.pose(point));self.server.applyChanges()

    def close(self):
        self.show(None,self.last_publish+1.)
        self.server.shutdown()
