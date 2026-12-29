# SPDX-License-Identifier: GPL-3.0-only
"""Factory assistant service calls, with stand-ins for ROS and the SDK messages."""

from concurrent.futures import Future
import importlib
import sys
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def robot(monkeypatch):
    for name in ('rclpy', 'rclpy.executors', 'rclpy.node', 'rclpy.qos', 'rclpy.signals',
                 'aimdk_msgs', 'aimdk_msgs.msg', 'aimdk_msgs.srv'):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    monkeypatch.delitem(sys.modules, 'q1_voice.robot', raising=False)
    module = importlib.import_module('q1_voice.robot')
    request = module.SetVoiceCutoff.Request
    request.MASK_REC, request.MASK_ALL = 1, 63
    request.side_effect = lambda **fields: fields
    yield module.Robot()
    sys.modules.pop('q1_voice.robot', None)


def answer(code=0, status=1):
    response = MagicMock()
    response.header.header.code = code
    response.header.status.value = status
    response.header.status.SUCCESS = 1
    future = Future()
    future.set_result(response)
    return future


def masks(robot):
    return [call.args[0]['mask'] for call in robot.cutoff.call_async.call_args_list]


def test_silence_keeps_the_microphone_and_restore_brings_everything_back(robot):
    robot.cutoff.call_async.side_effect = lambda request: answer()
    robot.silence_factory_assistant()
    robot.restore_factory_assistant()
    assert masks(robot) == [1, 63]


def test_a_lost_first_request_is_sent_again(robot, monkeypatch):
    monkeypatch.setattr(sys.modules['q1_voice.robot'], 'ANSWER_TIMEOUT', 0.01)
    lost = Future()
    robot.cutoff.call_async.side_effect = [lost, answer()]
    robot.silence_factory_assistant()
    assert masks(robot) == [1, 1]
    robot.cutoff.remove_pending_request.assert_called_once_with(lost)


@pytest.mark.parametrize('failure', [{'code': 5}, {'status': 2}])
def test_a_refusal_is_an_error(robot, failure):
    robot.cutoff.call_async.side_effect = [answer(**failure)]
    with pytest.raises(RuntimeError, match='refused'):
        robot.silence_factory_assistant()


def test_old_firmware_is_reported(robot):
    robot.cutoff.wait_for_service.return_value = False
    with pytest.raises(RuntimeError, match='1.2.2.7'):
        robot.silence_factory_assistant()
