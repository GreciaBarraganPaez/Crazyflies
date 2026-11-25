"""Regression coverage for imported recognition formats and checked clock routes."""
import unittest
from types import SimpleNamespace
from datetime import datetime
import math
import numpy as np
from app.gesture_features import FEATURE_COLUMNS,PAIR_FEATURE_COLUMNS
from app.two_hand_features import PAIR_FEATURE_COLUMNS as UNIFIED_COLUMNS
from app.model_features import LandmarkModelFeatures
from simulation.core.static_shapes import HOME,targets,SHAPES,_ASSIGNMENT
from simulation.core.continuous_trajectories import motion
from simulation.core.blended_transitions import compile_blend
from simulation.scenes.trajectories import rest,fleet_join,endpoint_lane_order
from simulation.formations.clock import geometry
from simulation.core.hub_protocol import decode,encode


class RecognitionFormats(unittest.TestCase):
    def test_single_and_unified_schemas_keep_dimensions_and_padding(self):
        hand=[SimpleNamespace(x=i*.01,y=i*.02,z=i*.003) for i in range(21)]
        single=LandmarkModelFeatures(FEATURE_COLUMNS)
        unified=LandmarkModelFeatures(UNIFIED_COLUMNS)
        one=single.encode([hand]);both=unified.encode([hand])
        self.assertEqual(one.shape,(63,));self.assertEqual(both.shape,(126,))
        np.testing.assert_allclose(one,both[:63]);np.testing.assert_allclose(both[63:],0.)
        np.testing.assert_allclose(unified.encode([hand,hand]),np.concatenate([one,one]))

    def test_joint_relative_schema_cannot_be_mistaken_for_unified(self):
        with self.assertRaises(ValueError):LandmarkModelFeatures(PAIR_FEATURE_COLUMNS)

    def test_clock_is_allowed_by_hub_protocol(self):
        packet=encode(client='test',action='clock',seq=1)
        self.assertEqual(decode(packet)['action'],'clock')


class ClockRoutes(unittest.TestCase):
    def test_static_clock_entry_and_exit_have_full_curve_certificates(self):
        for start,end in ((HOME,targets('clock')),(targets('clock'),HOME)):
            paths,bound=fleet_join(tuple(rest(p) for p in start),tuple(rest(p) for p in end))
            self.assertGreaterEqual(bound,.52)
            for path,goal in zip(paths,end):self.assertLess(math.dist(path[-1].evaluate(path[-1].duration),goal),1e-7)

    def test_clock_routes_at_multiple_times_preserve_depth_order(self):
        for hour,minute in ((0,0),(3,15),(6,30),(9,45),(11,59)):
            raw=geometry(datetime(2026,11,26,hour,minute))
            points=tuple(raw[i] for i in _ASSIGNMENT['clock'])
            for start,end in ((HOME,points),(points,HOME)):
                before=tuple(rest(p) for p in start);after=tuple(rest(p) for p in end)
                self.assertIsNotNone(endpoint_lane_order(before,after))
                self.assertGreaterEqual(fleet_join(before,after)[1],.52)

    def test_static_clock_is_not_advertised_as_a_moving_blend(self):
        from simulation.core.formation_registry import FORMATIONS,BLEND_REQUESTS
        self.assertFalse(FORMATIONS['clock'].supports_blending)
        self.assertNotIn('clock',BLEND_REQUESTS.values())
        with self.assertRaises(ValueError):compile_blend(motion('heart',.7),'clock')
