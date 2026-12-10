import math
from types import SimpleNamespace

import pytest

from Hardware_Implementation.crazyflie_ros_bridge import bounded_command


def twist(x=0.0, y=0.0, z=0.0, yaw=0.0):
    return SimpleNamespace(linear=SimpleNamespace(x=x, y=y, z=z), angular=SimpleNamespace(z=yaw))


def test_velocity_is_limited():
    assert bounded_command(twist(2, -2, 1, -3), .5, .25, 1) == (.5, -.5, .25, -1)


def test_non_finite_commands_are_rejected():
    with pytest.raises(ValueError): bounded_command(twist(math.nan), .5, .25, 1)
