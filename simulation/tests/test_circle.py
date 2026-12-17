import math
import unittest
from simulation.core.continuous_trajectories import motion, compile_trajectories
from simulation.core.formation_registry import FORMATIONS, GESTURES_BY_SHAPE, SHAPE_GESTURES, PERIODS
from simulation.core.hub_protocol import EVENTS
from simulation.core.static_shapes import COUNT, targets, minimum_distance
from simulation.formations.circle import CENTER_Z, RADIUS


class CircleTests(unittest.TestCase):
    def test_registered_like_the_other_formations(self):
        self.assertIn('circle', FORMATIONS)
        self.assertEqual(SHAPE_GESTURES[GESTURES_BY_SHAPE['circle']], 'circle')
        self.assertIn('circle', EVENTS)
        compile_trajectories('circle'); compile_trajectories('circle', entry=True)

    def test_drones_line_up_evenly_on_one_circle(self):
        points = targets('circle')
        self.assertEqual(len(points), COUNT)
        angles = sorted(math.atan2(z - CENTER_Z, x) % (2 * math.pi) for x, _, z in points)
        steps = [b - a for a, b in zip(angles, angles[1:])] + [angles[0] + 2 * math.pi - angles[-1]]
        for x, y, z in points:
            self.assertAlmostEqual(math.hypot(x, z - CENTER_Z), RADIUS)
            self.assertEqual(y, 0.)
        for step in steps:
            self.assertAlmostEqual(step, 2 * math.pi / COUNT)

    def test_all_drones_turn_together_slowly_and_keep_their_spacing(self):
        period = PERIODS['circle']
        previous = None
        for k in range(int(period / 0.25) + 1):
            state = motion('circle', k * 0.25)
            points = [p for p, _, _ in state]
            self.assertGreaterEqual(minimum_distance(points), 0.74)
            for p, v, _ in state:  # one common angular rate, every drone on the ring
                self.assertAlmostEqual(math.hypot(p[0], p[2] - CENTER_Z), RADIUS)
                self.assertAlmostEqual(math.hypot(*v), 2 * math.pi * RADIUS / period)
            if previous:
                for a, b in zip(previous, points):
                    self.assertLess(math.dist(a, b) / 0.25, 0.4)  # slow: under 0.4 m/s
            previous = points
        end = motion('circle', period)
        for (a, _, _), (b, _, _) in zip(motion('circle', 0.), end):
            self.assertLess(math.dist(a, b), 1e-9)  # exactly one turn per period


if __name__ == '__main__':unittest.main()
