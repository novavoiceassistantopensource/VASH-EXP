'''
shared/constants.py — System-wide constants, default configurations, and magic values.
'''

import sys
import pathlib
DEFAULT_SAMPLE_RATE = 16000
GEMINI_OUTPUT_SAMPLE_RATE = 24000
AUDIO_CHANNELS = 1
CHUNK_DURATION_MS = 20
CHUNK_SIZE = int(DEFAULT_SAMPLE_RATE * (CHUNK_DURATION_MS / 1000.0))
BYTES_PER_SAMPLE = 2
SILENT_PCM_40MS = b'\x00' * int(DEFAULT_SAMPLE_RATE * 0.04 * BYTES_PER_SAMPLE)
DEFAULT_WS_PORT = 8765
DEFAULT_HTTP_PORT = 5000

class VoiceStates:
    IDLE = 'IDLE'
    WAKE_WORD = 'WAKE_WORD'
    GREETING = 'GREETING'
    LISTENING = 'LISTENING'
    USER_SPEAKING = 'USER_SPEAKING'
    PROCESSING = 'PROCESSING'
    TOOL_EXECUTION = 'TOOL_EXECUTION'
    RESPONSE = 'RESPONSE'
    PLAYBACK = 'PLAYBACK'
    TIMEOUT = 'TIMEOUT'
    STANDBY = 'STANDBY'
    BRIEFING = 'BRIEFING'
    TEACHING_MODE = 'TEACHING_MODE'
    WAITING_FOR_CONFIRMATION = 'WAITING_FOR_CONFIRMATION'
    EVENT_ALERT_ACTIVE = 'EVENT_ALERT_ACTIVE'
    WAIT_FOR_USER_RESPONSE = 'WAIT_FOR_USER_RESPONSE'
    AUTO_REPLY_PROCESSING = 'AUTO_REPLY_PROCESSING'
    ERROR = 'ERROR'
    STOPPING = 'STOPPING'
    STOPPED = 'STOPPED'

GLOW_STATE_MAP = {VoiceStates.IDLE: 'standby', VoiceStates.STANDBY: 'standby', VoiceStates.WAKE_WORD: 'waking', VoiceStates.GREETING: 'assistant_speaking', VoiceStates.LISTENING: 'active', VoiceStates.USER_SPEAKING: 'user_speaking', VoiceStates.PROCESSING: 'thinking', VoiceStates.TOOL_EXECUTION: 'thinking', VoiceStates.RESPONSE: 'thinking', VoiceStates.PLAYBACK: 'assistant_speaking', VoiceStates.TIMEOUT: 'standby', VoiceStates.BRIEFING: 'assistant_speaking', VoiceStates.EVENT_ALERT_ACTIVE: 'waking', VoiceStates.WAIT_FOR_USER_RESPONSE: 'active', VoiceStates.AUTO_REPLY_PROCESSING: 'thinking', VoiceStates.ERROR: 'active', VoiceStates.STOPPING: 'standby', VoiceStates.STOPPED: 'standby'}
