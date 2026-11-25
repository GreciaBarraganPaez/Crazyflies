"""Reuse the eight-drone game with the hub's original ground-grid assignments."""
from simulation.scenes.hub_snake import PLAYER_HOME, build
from simulation.runtime.play_snake import PlayerRuntime


class HubPlayerRuntime(PlayerRuntime):
    def __init__(self, server):
        super().__init__(server)
        self.home = PLAYER_HOME
        self.builder = build
