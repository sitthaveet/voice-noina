#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Report whether this computer can run q1_voice. Read-only: it changes no robot setting,
# records nothing and never prints the API key.
# Usage: tools/check_q1.sh [ROBOT_IP]   (default 127.0.0.1, i.e. run on the robot)

cd "$(dirname "$0")/.." || exit 1
ROBOT_IP=${1:-127.0.0.1}

row() { printf '%-18s %s\n' "$1" "$2"; }
port() { timeout 3 bash -c "exec 3<>/dev/tcp/$ROBOT_IP/$1" 2>/dev/null && echo open || echo closed; }

row "System" "$(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}"), $(uname -m)"
row "CPU" "$(nproc) cores, load $(cut -d' ' -f1-3 /proc/loadavg)"
row "Memory" "$(free -m | awk '/^Mem/ {print $7 " MB available of " $2 " MB"}')"
row "Disk" "$(df -h "$HOME" | awk 'NR==2 {print $4 " free in the home folder"}')"
row "Python" "$(python3 --version 2>&1)"
if [ -n "${OPENAI_API_KEY:-}" ] || { [ -f .env ] && grep -q '^\(export \)\?OPENAI_API_KEY=.' .env; }; then
    row "API key" "found"
else
    row "API key" "not found (if it is set in this terminal, run: export OPENAI_API_KEY)"
fi
row "Speaker port 6001" "$(port 6001)"
code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' https://api.openai.com/v1/models 2>/dev/null)
row "OpenAI API" "$([ "$code" = 401 ] && echo reachable || echo "not reachable (HTTP ${code:-none})")"
if python3 -c "import aiortc, av, numpy; from openai.resources.live import AsyncLive" 2>/dev/null; then
    row "Python packages" "installed"
else
    row "Python packages" "missing (python3 -m pip install --user -r q1_voice/requirements.txt)"
fi

source tools/q1_environment.sh
if ! setup_q1_environment; then
    row "Q1 SDK messages" "missing, so the microphone was not checked"
    exit 1
fi
row "Q1 SDK messages" "found"

echo "Listening to the microphone topic for 5 seconds. Please talk to the robot."
python3 - <<'PY'
import time

import numpy as np
import rclpy
from aimdk_msgs.msg import RecResult
from rclpy.qos import qos_profile_sensor_data

rclpy.init()
node = rclpy.create_node('q1_voice_check')
blocks = []
node.create_subscription(RecResult, '/aima/agent/rec_result',
                         lambda msg: blocks.append((msg.frame_seq, bytes(msg.pcm))),
                         qos_profile_sensor_data)
end = time.monotonic() + 5
while time.monotonic() < end:
    rclpy.spin_once(node, timeout_sec=0.1)


def row(name, value):
    print(f'{name:<18} {value}')


if blocks:
    pcm = b''.join(data for _, data in blocks)
    lost = sum(max(0, b[0] - a[0] - 1) for a, b in zip(blocks, blocks[1:]))
    peak = int(np.abs(np.frombuffer(pcm, dtype='<i2').astype(np.int32)).max()) if pcm else 0
    row('Microphone', f'{len(blocks)} blocks of {len(blocks[0][1])} bytes, '
                      f'{len(pcm) / 32000:.1f} s of audio, {lost} lost, peak {peak} of 32767')
else:
    row('Microphone', 'no audio. Check developer mode and the firmware (1.2.2.7 or later).')
services = [name for name, _ in node.get_service_names_and_types()]
found = '/aima/agent/speech/cutoff' in services
row('Factory assistant', 'can be switched off' if found else 'switch-off service not found')
rclpy.shutdown()
PY
