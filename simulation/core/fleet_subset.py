"""Scope existing controllers to selected drones without changing the ROS node."""
from types import SimpleNamespace


class FleetSubset:
    def __init__(self, fleet, names):
        self._fleet = fleet
        self.crazyfliesByName = {name: fleet.crazyfliesByName[name] for name in names}
        self.crazyflies = list(self.crazyfliesByName.values())

    def __getattr__(self, key):
        return getattr(self._fleet, key)

    def takeoff(self, targetHeight, duration):
        for drone in self.crazyflies:
            drone.takeoff(targetHeight=targetHeight, duration=duration)

    def land(self, targetHeight, duration):
        for drone in self.crazyflies:
            drone.land(targetHeight=targetHeight, duration=duration)


def subset(swarm, names):
    return SimpleNamespace(allcfs=FleetSubset(swarm.allcfs, names), timeHelper=swarm.timeHelper)
