# SPDX-License-Identifier: GPL-3.0-only
"""Talk with the Q1 in Thai: python3 -m q1_voice (see tools/start_q1_voice.sh)."""

import argparse
import asyncio
import signal
import sys

from q1_voice.audio import Q1Audio


def parse_args(args=None):
    parser = argparse.ArgumentParser(prog='q1_voice', description='Talk with the Q1 in Thai.')
    parser.add_argument('--robot-ip', default='127.0.0.1',
                        help='address of the Q1 speaker port (default: this machine)')
    parser.add_argument('--voice', help='GPT-Live voice, e.g. marin, cedar or coral')
    parser.add_argument('--half-duplex', action='store_true',
                        help='close the microphone while the robot speaks. Use it if the robot '
                             'answers its own voice. You can then no longer interrupt it.')
    parser.add_argument('--restore', action='store_true',
                        help='only switch the factory assistant back on, then exit')
    return parser.parse_args(args)


SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)  # SIGHUP: the SSH session closed


async def _until_signal(conversation):
    """Run until it fails or a signal ends it, so that cleanup always runs."""
    task = asyncio.ensure_future(conversation)
    loop = asyncio.get_running_loop()
    stopped = []

    def stop(sig):
        if not stopped:  # a second signal must not interrupt the cleanup
            stopped.append(sig)
            task.cancel()

    for sig in SIGNALS:
        loop.add_signal_handler(sig, stop, sig)
    try:
        await task
    except asyncio.CancelledError:
        if not stopped:
            raise


def _on_signals(handler):
    for sig in SIGNALS:
        signal.signal(sig, handler)


def run(robot, options, talk):
    """Returns an exit code. The factory assistant is on again afterwards."""
    if options.restore:
        robot.restore_factory_assistant()
        robot.log.info('The factory assistant is on')
        return 0
    _on_signals(signal.default_int_handler)  # raise KeyboardInterrupt, also on SIGTERM
    try:
        with Q1Audio(options.robot_ip, half_duplex=options.half_duplex) as audio:
            robot.silence_factory_assistant()
            robot.listen(audio.hear)
            audio.wait_for_microphone()
            try:
                asyncio.run(_until_signal(talk(audio, robot.log, options.voice)))
            finally:
                _on_signals(signal.SIG_IGN)  # asyncio put the default handlers back
        return 0
    except KeyboardInterrupt:  # before the conversation started
        return 130
    except Exception as exc:
        robot.log.error(f'{type(exc).__name__}: {exc}')
        return 1
    finally:
        _on_signals(signal.SIG_IGN)  # nothing may interrupt the next step
        try:
            robot.restore_factory_assistant()
        except Exception as exc:
            robot.log.error(f'The factory assistant may still be off: {exc}. '
                            'Run tools/start_q1_voice.sh --restore')


def main():
    options = parse_args()
    # Imported here so that --help works without ROS.
    from q1_voice.robot import Robot
    from q1_voice.session import talk

    robot = Robot()
    try:
        return run(robot, options, talk)
    finally:
        robot.close()


if __name__ == '__main__':
    sys.exit(main())
