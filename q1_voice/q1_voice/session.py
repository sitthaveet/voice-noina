# SPDX-License-Identifier: GPL-3.0-only
"""The Q1's GPT-Live conversation. Talk only: no camera and no robot tools yet."""

from er_goto.live_webrtc import LivePeer
from er_goto.voice import VoiceCommands, _conversation
from q1_voice.audio import SPEAKER_RATE

SESSION = {
    'model': 'gpt-live-1.2',
    'instructions': (
        "You are Q1 (คิววัน), a small, friendly humanoid robot, 88 cm tall. "
        "Speak Thai by default, in natural, everyday spoken Thai. If the speaker uses another "
        "language, answer in that language and return to Thai when they do. "
        "Choose one polite Thai particle that fits your voice and keep to it. "
        "Be warm, curious and brief: one or two short sentences unless asked for more. "
        "For now you can only listen and talk. You cannot see, walk, dance or gesture. If asked "
        "to, say so plainly and never pretend that you did it.\n"
        "Interruption policy\nListen while speaking and yield to interruptions.\n"
        "Delegation policy\nAnswer everyday conversation yourself. Delegate only questions that "
        "need careful reasoning."
    ),
    'delegation': {'type': 'responses', 'responses': {
        'model': 'gpt-6-luna',
        'instructions': ("Answer briefly, in the speaker's language, for a robot to say aloud. "
                         "The robot cannot see or move. Never claim that it did."),
    }},
}


def session_config(voice=None):
    return dict(SESSION, audio={'output': {'voice': voice}}) if voice else SESSION


async def talk(audio, log, voice=None):
    """Hold one conversation. Returns only by raising, when it is cancelled or fails."""
    peer = LivePeer(audio, None, log, playback_rate=SPEAKER_RATE)
    try:
        await peer.connect(session_config(voice))
        await _conversation(peer, VoiceCommands(), log)
    finally:
        await peer.close()
