import math
import unittest
from app.hub_input import HubInput
from app.follow_selection import FollowSelection
from simulation.core.follow_demo import FollowDemo,destination,PERSON_SPEED
from simulation.core.follow_motion import spatial_target,step,SPATIAL_BOUNDS,MAX_SPEED,MAX_ACCEL
from simulation.scenes.trajectories import rest


class SpatialFollowTests(unittest.TestCase):
    def test_metric_targets_are_separate_from_normalized_camera_input(self):
        self.assertEqual(spatial_target((1.,.5,2.7)),(1.,.5,2.7))
        for p in ((0,0),(0,0,9),(float('nan'),0,2),(0,True,2)):
            with self.assertRaises(ValueError):spatial_target(p)
        self.assertEqual(destination((100,-100,100)),(3.5,-1.5,4.8))

    def test_proxy_walks_to_dragged_destination_without_teleporting(self):
        demo=FollowDemo();demo.reset((-2.75,-1.3,2.7),0.)
        before=demo.person;demo.move((3.5,3.5,4.8))
        demo.update((-2.75,-1.3,2.7),.1)
        self.assertLessEqual(math.dist(before,demo.person),PERSON_SPEED*.1+1e-10)

    def test_follow_moves_in_xyz_preserves_joins_and_person_clearance(self):
        demo=FollowDemo();state=rest((-2.75,-1.3,2.7));demo.reset(state[0],0.)
        positions=[];smallest=100.
        for i in range(900):
            if i%180==0:demo.move(((2.,2.,4.3),(-2.,-1.,2.),(2.,3.,3.8),(0.,0.,2.7),(-1.,1.,3.5))[i//180])
            target=demo.update(state[0],(i+1)*.1)
            spatial_target(target)
            piece=step(state,target,.3,bounds=SPATIAL_BOUNDS)
            for d in range(3):self.assertLess(math.dist(piece.evaluate(0,d),state[d]),1e-9)
            state=tuple(piece.evaluate(.1,d) for d in range(3));positions.append(state[0])
            smallest=min(smallest,math.dist(state[0],demo.person))
            self.assertLessEqual(math.dist(state[1],(0,0,0)),MAX_SPEED)
            self.assertLessEqual(math.dist(state[2],(0,0,0)),MAX_ACCEL+1e-9)
        for axis in range(3):self.assertGreater(max(p[axis] for p in positions)-min(p[axis] for p in positions),1.)
        self.assertGreater(smallest,1.2)

    def test_follow_submenu_can_select_demo_without_any_new_arming_pose(self):
        status=dict(session='test',epoch=0,mode='menu',phase='menu',state='grounded',armed=False)
        choice=FollowSelection();choice.open(status);gate=HubInput(cooldown=0)
        self.assertIsNone(gate.update('three',0.,choice.status(status)))
        self.assertEqual(gate.update('three',.8,choice.status(status)),'select_follow_demo')
