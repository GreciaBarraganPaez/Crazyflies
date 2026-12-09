import unittest
import numpy as np
from app.drone_view import scene_points,render_drones
from simulation.core.static_shapes import HOME
from simulation.visualization.formation_colors import ColorAnimator


class DroneViewTests(unittest.TestCase):
    def test_invalid_or_missing_positions_are_not_drawn_as_live_drones(self):
        for scene in (None,{},dict(points=[]),dict(points=[[float('nan'),0,0]]*19),
                      dict(points=[[True,0,0]]*19),dict(points=[[0,0]]*19)):
            self.assertIsNone(scene_points(scene))
        self.assertEqual(render_drones(None,'menu').shape,(360,580,3))

    def test_measured_position_changes_and_depth_are_visible(self):
        scene=dict(points=[list(p) for p in HOME])
        first=render_drones(scene,'formations',animator=ColorAnimator())
        scene['points'][0][0]+=2.
        second=render_drones(scene,'formations',animator=ColorAnimator())
        self.assertFalse(np.array_equal(first,second))
        self.assertFalse(np.array_equal(second,render_drones(scene,'formations',angled=True)))

    def test_snake_roles_and_follow_feedback_render_with_the_same_positions(self):
        scene=dict(points=[list(p) for p in HOME],roles=['head']+['food']*7,head=0)
        snake=render_drones(scene,'snake')
        follow=render_drones(scene,'follow',follow={'state':'hover'})
        self.assertEqual(snake.shape,follow.shape)
        self.assertFalse(np.array_equal(snake,follow))
