#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Load ROS 2 Humble and the Q1 SDK messages. Source this file from the q1_voice scripts.

setup_q1_environment() {
    local setup
    if [ -z "${ROS_DISTRO:-}" ]; then
        if [ ! -f /opt/ros/humble/setup.bash ]; then
            echo "ROS 2 Humble not found in /opt/ros/humble" >&2
            return 1
        fi
        source /opt/ros/humble/setup.bash
    fi
    if ! python3 -c "import aimdk_msgs.msg" 2>/dev/null; then
        for setup in "${Q1_SDK:+$Q1_SDK/install/setup.bash}" \
                     "$HOME/qyro-q1-sdk/install/setup.bash" "$HOME/qyro_sdk/install/setup.bash"; do
            if [ -n "$setup" ] && [ -f "$setup" ]; then
                source "$setup"
                break
            fi
        done
    fi
    if ! python3 -c "import aimdk_msgs.msg" 2>/dev/null; then
        echo "The Q1 SDK messages (aimdk_msgs) are not built. In the qyro-q1-sdk folder run:" >&2
        echo "  colcon build --packages-select aimdk_msgs" >&2
        echo "Then set Q1_SDK to that folder, e.g. export Q1_SDK=\$HOME/qyro-q1-sdk" >&2
        return 1
    fi
    export RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}
}
