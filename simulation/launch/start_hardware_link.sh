#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export PYTHONPATH="$PWD:${PYTHONPATH:-}"
echo 'Virtual hardware link: physical drone 1 <-> virtual cf231 -> /swarmgesture/hardware/cmd_vel'
exec python3 -m Hardware_Implementation.virtual_velocity_adapter \
  --ros-args -p use_sim_time:=true -p virtual_frame:=cf231 -p fixed_frame:=world
