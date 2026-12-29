# SPDX-License-Identifier: GPL-3.0-only
"""Whole conversations with a local WebRTC peer, and the factory assistant switch."""

import asyncio
import json
import os
import signal
import threading
import time
from unittest.mock import MagicMock, Mock

from aiortc import AudioStreamTrack, RTCConfiguration, RTCPeerConnection, RTCSessionDescription
import pytest

from er_goto import live_webrtc as rtc
from q1_voice import __main__ as cli
from q1_voice.session import SESSION, session_config, talk


def test_the_ai_gets_no_tools_and_no_camera():
    assert 'tools' not in SESSION['delegation']['responses']
    assert session_config() is SESSION and 'audio' not in SESSION
    assert session_config('cedar')['audio'] == {'output': {'voice': 'cedar'}}


def test_conversation_plays_48_khz_and_ends_with_the_microphone(monkeypatch):
    async def exercise():
        server = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        broken = threading.Event()
        heard = asyncio.Event()
        audio = Mock()

        def read():
            time.sleep(0.02)
            if broken.is_set():
                raise RuntimeError('microphone stopped')
            return b'\x01\x00' * 320

        audio.read.side_effect = read

        @server.on('track')
        def on_track(track):
            async def listen():
                await track.recv()
                heard.set()
            server.listening = asyncio.ensure_future(listen())

        @server.on('datachannel')
        def on_channel(channel):
            channel.on('message', lambda raw: json.loads(raw)['type'] == 'session.close'
                       and channel.send('{"type":"session.closed"}'))
            channel.send('{"type":"session.started"}')

        async def answer(session, sdp):
            assert session['audio']['output']['voice'] == 'cedar'
            assert 'm=audio' in sdp and 'm=video' not in sdp
            await server.setRemoteDescription(RTCSessionDescription(type='offer', sdp=sdp))
            server.addTrack(AudioStreamTrack())
            await server.setLocalDescription(await server.createAnswer())
            return server.localDescription

        monkeypatch.setattr(rtc, '_answer', answer)
        conversation = asyncio.ensure_future(talk(audio, Mock(), 'cedar'))
        try:
            await asyncio.wait_for(heard.wait(), 5)
            while not audio.play.called:
                await asyncio.sleep(0.01)
            assert len(audio.play.call_args.args[0]) == 1920  # 20 ms at 48 kHz
            broken.set()
            with pytest.raises(RuntimeError, match='microphone stopped'):
                await asyncio.wait_for(conversation, 3)
        finally:
            conversation.cancel()
            await asyncio.gather(conversation, return_exceptions=True)
            await server.close()

    asyncio.run(exercise())


@pytest.fixture
def robot(monkeypatch):
    monkeypatch.setattr(cli, 'Q1Audio', MagicMock())
    before = {sig: signal.getsignal(sig) for sig in cli.SIGNALS}
    yield Mock()
    for sig, handler in before.items():
        signal.signal(sig, handler)


def steps(robot):
    return [call[0] for call in robot.method_calls if 'factory' in call[0]]


BOTH = ['silence_factory_assistant', 'restore_factory_assistant']


@pytest.mark.parametrize('sig', cli.SIGNALS)
def test_a_signal_closes_the_session_and_restores_the_factory_assistant(robot, sig):
    closed = []

    async def talking(audio, log, voice):
        try:
            os.kill(os.getpid(), sig)
            await asyncio.sleep(5)
        finally:
            os.kill(os.getpid(), sig)  # an impatient second Ctrl+C
            await asyncio.sleep(0.05)
            closed.append(True)

    assert cli.run(robot, cli.parse_args([]), talking) == 0
    assert closed and steps(robot) == BOTH


@pytest.mark.parametrize('sig', cli.SIGNALS)
def test_a_signal_before_the_conversation_also_restores(robot, sig):
    robot.listen.side_effect = lambda hear: os.kill(os.getpid(), sig)
    assert cli.run(robot, cli.parse_args([]), Mock()) == 130
    assert steps(robot) == BOTH


def test_a_failed_conversation_restores_and_reports(robot):
    async def failing(audio, log, voice):
        raise ConnectionError('Live session closed')

    assert cli.run(robot, cli.parse_args([]), failing) == 1
    assert steps(robot) == BOTH
    assert 'Live session closed' in robot.log.error.call_args.args[0]


def test_a_failed_restore_says_how_to_repair_it(robot):
    async def failing(audio, log, voice):
        raise ConnectionError('lost')

    robot.restore_factory_assistant.side_effect = RuntimeError('did not answer')
    assert cli.run(robot, cli.parse_args([]), failing) == 1
    assert '--restore' in robot.log.error.call_args.args[0]


def test_restore_only(robot):
    assert cli.run(robot, cli.parse_args(['--restore']), None) == 0
    assert steps(robot) == ['restore_factory_assistant']
    cli.Q1Audio.assert_not_called()
