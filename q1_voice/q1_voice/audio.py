# SPDX-License-Identifier: GPL-3.0-only
"""Q1 microphone and speaker behind the audio interface that LivePeer expects."""

import socket
import threading
import time

import numpy as np

MIC_RATE = 16000        # /aima/agent/rec_result: mono, 16-bit little-endian
MIC_BLOCK = 640         # bytes, 20 ms
MIC_BACKLOG = 32000     # bytes, 1 s. Older speech is dropped so that replies stay prompt.
MIC_GAP = 0.3           # s to wait for the next block before sending silence
MIC_TIMEOUT = 5.0       # s without any microphone audio before the session ends

SPEAKER_RATE = 48000    # PulseAudio simple protocol on TCP port 6001: mono, 16-bit
SPEAKER_PORT = 6001
SPEAKER_BLOCK = 1920    # bytes, 20 ms
SPEAKER_BACKLOG = 96000  # bytes, 1 s
SPEAKER_LATE = 19200    # bytes, 0.2 s. With more waiting, silence is skipped to catch up.
SPEAKER_LEAD = 0.1      # s of sound handed to PulseAudio ahead of time

SPEECH_PEAK = 200       # a louder sample counts as the robot speaking
ECHO_TAIL = 0.4         # s the microphone stays closed after a reply in half duplex


def _speech(pcm):
    samples = np.frombuffer(pcm, dtype='<i2').astype(np.int32)
    return samples.size > 0 and np.abs(samples).max() > SPEECH_PEAK


class Q1Audio:
    """hear() takes microphone PCM from ROS, read() and play() serve the Live session."""

    def __init__(self, host, port=SPEAKER_PORT, half_duplex=False):
        self.address = (host, port)
        self.half_duplex = half_duplex
        self.mic = bytearray()
        self.speaker = bytearray()
        self.condition = threading.Condition()
        self.error = None
        self.closed = False
        self.last_heard = None
        self.quiet_at = 0.0  # when the robot's own voice has died away

    def __enter__(self):
        try:
            self.socket = socket.create_connection(self.address, timeout=5)
        except OSError as exc:
            raise RuntimeError(f'Cannot open the Q1 speaker at {self.address[0]}:{self.address[1]}'
                               f' ({exc}). Is the PulseAudio TCP playback module loaded?') from exc
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.writer = threading.Thread(target=self._write, daemon=True)
        self.writer.start()
        return self

    def __exit__(self, *exc):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.writer.join(timeout=1)
        self.socket.close()

    # -------------------------------------------------------------- microphone

    def hear(self, pcm):
        """Called from the ROS thread with blocks of any size."""
        with self.condition:
            self.last_heard = time.monotonic()
            self.mic.extend(pcm)
            excess = len(self.mic) - MIC_BACKLOG
            if excess > 0:
                del self.mic[:excess + excess % 2]
            self.condition.notify_all()

    def wait_for_microphone(self, timeout=MIC_TIMEOUT):
        with self.condition:
            if not self.condition.wait_for(lambda: self.last_heard is not None, timeout):
                raise RuntimeError('The Q1 sends no microphone audio on /aima/agent/rec_result. '
                                   'It needs firmware 1.2.2.7 or later and the microphone '
                                   'permission in the app.')

    def start(self):
        """Forget what was said before the session was ready."""
        with self.condition:
            self.mic.clear()
            self.last_heard = time.monotonic()

    def read(self):
        """20 ms of microphone audio, or silence across a short gap in the topic."""
        with self.condition:
            self.condition.wait_for(lambda: len(self.mic) >= MIC_BLOCK or self.error, MIC_GAP)
            if self.error:
                raise RuntimeError(self.error)
            if len(self.mic) >= MIC_BLOCK:
                pcm = bytes(self.mic[:MIC_BLOCK])
                del self.mic[:MIC_BLOCK]
            elif time.monotonic() - self.last_heard > MIC_TIMEOUT:
                raise RuntimeError('The Q1 microphone stopped delivering audio')
            else:
                pcm = bytes(MIC_BLOCK)
            if self.half_duplex and time.monotonic() < self.quiet_at:
                pcm = bytes(len(pcm))
            return pcm

    # ----------------------------------------------------------------- speaker

    def play(self, pcm):
        with self.condition:
            if self.error:
                raise RuntimeError(self.error)
            self.speaker.extend(pcm)
            excess = len(self.speaker) - SPEAKER_BACKLOG
            if excess > 0:
                del self.speaker[:excess + excess % 2]
            if _speech(pcm):
                queued = len(self.speaker) / (2 * SPEAKER_RATE)
                self.quiet_at = time.monotonic() + queued + SPEAKER_LEAD + ECHO_TAIL
            self.condition.notify_all()

    def _write(self):
        """Send sound at the speed it plays. Sending it all at once would fill the
        network buffers, and the robot would keep talking long after an interruption."""
        due = 0.0  # when the next block starts to play
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.speaker or self.closed)
                if self.closed:
                    return
                block = bytes(self.speaker[:SPEAKER_BLOCK])
                del self.speaker[:SPEAKER_BLOCK]
                late = len(self.speaker) > SPEAKER_LATE
            if late and not _speech(block):
                continue
            now = time.monotonic()
            due = max(due, now)
            time.sleep(max(0.0, due - now - SPEAKER_LEAD))
            due += len(block) / (2 * SPEAKER_RATE)
            try:
                self.socket.sendall(block)
            except OSError as exc:
                with self.condition:
                    self.error = f'The Q1 speaker connection failed: {exc}'
                    self.condition.notify_all()
                return
