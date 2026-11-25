"""Hand following stays bounded, joins p/v/a and brakes on tracking loss."""
import math
import unittest
from simulation.core.follow_motion import camera_target, step, MAX_SPEED
from simulation.scenes.trajectories import rest, evaluate
from simulation.scenes.hub_snake import PLAYER_HOME, build


class FollowTests(unittest.TestCase):
    def test_camera_mapping_and_invalid_values(self):
        self.assertEqual(camera_target((0,0)),(-3.5,-1.3,4.8))
        self.assertAlmostEqual(camera_target((1,1))[2],1.8)
        for point in ((-1,0),(0,2),(float('nan'),.5)):
            with self.assertRaises(ValueError): camera_target(point)

    def test_moving_targets_preserve_continuity_and_brake(self):
        state=rest((-2.75,-1.3,2.7))
        for i in range(600):
            target=camera_target(((i//80)%2,(i//130)%2)) if i<500 else state[0]
            path=step(state,target,duration=.3)
            for d in range(3): self.assertLess(math.dist(path.evaluate(0,d),state[d]),1e-9)
            state=tuple(path.evaluate(.1,d) for d in range(3))
            self.assertLessEqual(max(abs(v) for v in state[1]),MAX_SPEED)
            self.assertLessEqual(max(abs(a) for a in state[2]),1.31)
            self.assertGreater(state[0][2],1.0)
        self.assertLess(math.dist(state[1],(0,0,0)),1e-6)

    def test_hub_snake_returns_to_original_assigned_grid(self):
        plan,exit_plan=build('start',tuple(rest(p) for p in PLAYER_HOME),None,{})
        self.assertGreaterEqual(plan.bound,.52)
        self.assertGreaterEqual(exit_plan.bound,.52)
        for path,point in zip(exit_plan.paths,PLAYER_HOME):
            self.assertLess(math.dist(evaluate(path,exit_plan.duration)[0],point),1e-7)
