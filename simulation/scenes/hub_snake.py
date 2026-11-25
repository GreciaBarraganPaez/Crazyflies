"""Playable Snake plans using the hub's original eight home assignments."""
from simulation.core.static_shapes import HOME
from simulation.scenes.play_snake import enter_plan, step_plan
from simulation.scenes.snake import ScenePlan
from simulation.scenes.trajectories import fleet_join, rest

PLAYER_HOME = HOME[:8]


def exit_plan(start):
    paths, bound = fleet_join(start, tuple(rest(p) for p in PLAYER_HOME))
    return ScenePlan(paths, None, 'grid', bound)


def build(kind, start, scene, payload):
    plan = (enter_plan(start) if kind == 'start' else exit_plan(start)
            if kind == 'return' else step_plan(scene, payload.get('direction')))
    # The standalone game's blocked-path exit uses its own eight-drone grid.
    if plan.after is None and kind == 'step': plan = exit_plan(scene.states())
    return plan, exit_plan(plan.after.states()) if plan.after is not None else None
