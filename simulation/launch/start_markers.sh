#!/usr/bin/env bash
# ROS 2 setup.bash expects some variables to be unset; do not enable `set -u` here.
set -eo pipefail
if pgrep -f '^(python3|/usr/bin/python3) ((drone_markers|snake_markers|play_snake_markers|hub_markers)\.py|-m simulation\.visualization\.(drone_markers|snake_markers|play_snake_markers|hub_markers))( |$)' >/dev/null; then
    echo 'Drone markers are already running. Stop that marker terminal before restarting it.' >&2
    exit 2
fi
source /opt/ros/jazzy/setup.bash
export PYTHONPATH="$HOME/.local/share/swarmgesture/python:$HOME/crazyflie-firmware/build:${PYTHONPATH:-}"
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
marker_module=drone_markers
if [[ "${1:-formations}" == hub ]]; then marker_module=hub_markers; fi
exec python3 -m "simulation.visualization.$marker_module" \
    --ros-args -p use_sim_time:=true
