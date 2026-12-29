#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Talk with the PrimeBOT Q1 in Thai through GPT-Live. The robot does not move.

cd "$(dirname "$0")/.." || exit 1

case " $* " in
    *" --help "*|*" -h "*)
        PYTHONPATH="er_goto:q1_voice" exec python3 -m q1_voice --help
        ;;
esac

# OPENAI_API_KEY from .env, if there is one (see .env.example)
if [ -f .env ]; then
    set -a
    source .env
    set +a
fi

source tools/q1_environment.sh
setup_q1_environment || exit 1

if [[ " $* " != *" --restore "* ]]; then
    if [ -z "${OPENAI_API_KEY:-}" ]; then
        echo "OPENAI_API_KEY is not set. If 'echo \${#OPENAI_API_KEY}' prints a number above 0 in" >&2
        echo "this terminal, run 'export OPENAI_API_KEY' first. Otherwise put it in .env." >&2
        exit 1
    fi
    if ! python3 -c "import aiortc, av, numpy; from openai.resources.live import AsyncLive"; then
        echo "Install the dependencies: python3 -m pip install --user -r q1_voice/requirements.txt" >&2
        exit 1
    fi
fi

# nice: the robot's motion control always goes first when both share a computer.
export PYTHONPATH="$PWD/er_goto:$PWD/q1_voice${PYTHONPATH:+:$PYTHONPATH}"
exec nice -n 10 python3 -m q1_voice "$@"
