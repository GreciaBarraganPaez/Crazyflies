#!/usr/bin/env bash
# ROS 2 setup.bash expects some variables to be unset; do not enable `set -u` here.
set -eo pipefail
if pgrep -f '^(python3|/usr/bin/python3) ((gesture_bridge|heart_animation_bridge|formation_animation_bridge|smooth_animation_bridge|snake_controller|play_snake_controller|hub_controller)\.py|-m simulation\.controllers\.(gesture_bridge|heart_animation_bridge|formation_animation_bridge|smooth_animation_bridge|snake_controller|play_snake_controller|hub_controller)|-m simulation\.tools\.hub_console)( |$)' >/dev/null; then
    echo 'A bridge is already running. Land, stop that bridge with Ctrl+C, then restart only terminal 2.' >&2
    exit 2
fi
source /opt/ros/jazzy/setup.bash
export PYTHONPATH="$HOME/.local/share/swarmgesture/python:$HOME/crazyflie-firmware/build:${PYTHONPATH:-}"
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
mode="${1:-animations}"
if [[ "$mode" == hub ]]; then exec python3 -m simulation.tools.hub_console; fi
case "$mode" in
    animations) controller=smooth_animation_bridge ;;
    heart) controller=heart_animation_bridge ;;
    static) controller=gesture_bridge ;;
    snake) controller=snake_controller ;;
    snake-player) controller=play_snake_controller ;;
    *) echo "Unknown formation mode: $mode" >&2; exit 2 ;;
esac
echo "SwarmGesture bridge: mode=$mode; controller=$controller"
exec python3 -m "simulation.controllers.$controller" --run-sim --fast-test \
    --ros-args -p use_sim_time:=true
