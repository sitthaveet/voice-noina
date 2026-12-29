# SPDX-License-Identifier: GPL-3.0-only
"""Q1 audio against a local TCP server in place of the robot's PulseAudio port."""

import socket
import threading
import time

import numpy as np
import pytest

from q1_voice import audio as q1
from q1_voice.audio import MIC_BACKLOG, MIC_BLOCK, SPEAKER_RATE, Q1Audio

VOICE = np.full(960, 5000, dtype='<i2').tobytes()  # 20 ms at 48 kHz
SILENCE = bytes(1920)


class Speaker:
    def __init__(self):
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        self.received = bytearray()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        self.client, _ = self.server.accept()
        try:
            while data := self.client.recv(65536):
                self.received.extend(data)
        except OSError:
            pass


@pytest.fixture
def speaker():
    speaker = Speaker()
    yield speaker
    speaker.server.close()


def wait_until(condition, timeout=3):
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, 'timed out'
        time.sleep(0.005)


def test_microphone_blocks_of_any_size_become_20_ms(speaker):
    pcm = np.arange(2048, dtype='<i2').tobytes()
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        audio.hear(b'\x07\x00' * 5000)  # said before the session was ready
        audio.start()
        for start in range(0, len(pcm), 1024):
            audio.hear(pcm[start:start + 1024])
        blocks = [audio.read() for _ in range(6)]
        assert all(len(block) == MIC_BLOCK for block in blocks)
        assert b''.join(blocks) == pcm[:6 * MIC_BLOCK]


def test_late_reader_hears_only_the_newest_second(speaker):
    pcm = np.arange(32000, dtype='<i2').tobytes()
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        audio.start()
        audio.hear(pcm)
        assert audio.read() == pcm[-MIC_BACKLOG:][:MIC_BLOCK]


def test_short_gap_is_silence_and_a_long_one_ends_the_session(speaker, monkeypatch):
    monkeypatch.setattr(q1, 'MIC_GAP', 0.02)
    monkeypatch.setattr(q1, 'MIC_TIMEOUT', 0.15)
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        audio.start()
        assert audio.read() == bytes(MIC_BLOCK)
        time.sleep(0.15)
        with pytest.raises(RuntimeError, match='stopped delivering'):
            audio.read()


def test_missing_microphone_is_reported(speaker):
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        with pytest.raises(RuntimeError, match='no microphone audio'):
            audio.wait_for_microphone(timeout=0.01)
        audio.hear(bytes(320))
        audio.wait_for_microphone(timeout=0.01)


def test_speaker_gets_sound_at_playing_speed(speaker):
    """Sound handed over early keeps playing after an interruption."""
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        start = time.monotonic()
        for _ in range(25):  # 0.5 s
            audio.play(VOICE)
        time.sleep(0.2)
        played = (time.monotonic() - start) * 2 * SPEAKER_RATE
        assert len(speaker.received) <= played + 2 * SPEAKER_RATE * q1.SPEAKER_LEAD + 2 * 1920
        wait_until(lambda: len(speaker.received) == 25 * 1920)
        assert speaker.received == VOICE * 25


def test_speaker_skips_silence_only_while_it_is_late(speaker):
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        audio.play(SILENCE * 30 + VOICE)
        wait_until(lambda: speaker.received.endswith(VOICE))
        assert len(speaker.received) < 15 * 1920


def test_half_duplex_closes_the_microphone_while_speaking(speaker, monkeypatch):
    monkeypatch.setattr(q1, 'ECHO_TAIL', 0.05)
    speech = b'\x07\x00' * 320
    with Q1Audio('127.0.0.1', speaker.port, half_duplex=True) as audio:
        audio.start()
        audio.play(SILENCE)
        audio.hear(speech)
        assert audio.read() == speech
        audio.play(VOICE)
        audio.hear(speech)
        assert audio.read() == bytes(MIC_BLOCK)
        time.sleep(0.25)
        audio.hear(speech)
        assert audio.read() == speech


def test_lost_speaker_ends_the_session(speaker):
    with Q1Audio('127.0.0.1', speaker.port) as audio:
        audio.play(VOICE)
        wait_until(lambda: speaker.received)
        speaker.client.shutdown(socket.SHUT_RDWR)
        speaker.client.close()

        def failed():
            try:
                audio.play(VOICE)
            except RuntimeError as exc:
                return 'speaker connection failed' in str(exc)

        wait_until(failed)
        with pytest.raises(RuntimeError, match='speaker connection failed'):
            audio.read()


def test_closed_speaker_port_says_what_to_check():
    with socket.create_server(('127.0.0.1', 0)) as server:
        port = server.getsockname()[1]
    with pytest.raises(RuntimeError, match='Cannot open the Q1 speaker'):
        Q1Audio('127.0.0.1', port).__enter__()
