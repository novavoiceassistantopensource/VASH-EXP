'''
core/logging/latency_tracker.py — Precision Latency Measurement for Voice Engine
Unified high-precision latency tracking across T0–T10 timestamps without locks on audio path.
'''

import time
import logging
from collections import deque
from typing import (Optional, Dict, List)
log = logging.getLogger('Core.Latency')

class LatencyTracker:
    '''
    Tracks and reports real-time latency across distinct voice pipeline stages:
    1. VAD / Hangover: Time from user finished speaking to audio frame dispatch
    2. Turn Finalized (T1): Time from user turn completion to single finalized STT transcript
    3. Network + Model (TTFB / T3): Time from last audio sent to first model audio chunk received
    4. Playback Buffer (T5): Time from first model chunk received to speaker output start
    5. Total Perceived Latency (TTFA): Full roundtrip from silence to voice response
    '''

    def __init__(self, window_size: int=50, log_each_turn: bool=True):
        self.window_size = window_size
        self.log_each_turn = log_each_turn
        self._t_wake_detected = None
        self._t_active_entered = None
        self._t_mic_ready = None
        self._t_speech_detected = None
        self._t_user_started = None
        self._t_stt_started = None
        self._t_stt_first = None
        self._t_stt_transcript = None
        self._t_speech_ended = None
        self._t_user_stopped = None
        self._t_turn_finalized = None
        self._t_gemini_send = None
        self._t_audio_sent = None
        self._t_gemini_first_token = None
        self._t_first_byte = None
        self._t_tts_started = None
        self._t_playback_started = None
        self.current_turn_id = 'TURN_001'
        self.current_session_id = 'default'
        self.turns_completed = 0
        self.history_vad_hangover = deque(maxlen=window_size)
        self.history_turn_finalized = deque(maxlen=window_size)
        self.history_network_model = deque(maxlen=window_size)
        self.history_playback_buffer = deque(maxlen=window_size)
        self.history_total_perceived = deque(maxlen=window_size)

    def reset_turn(self):
        '''Clears current turn timestamps to avoid stale measurements.'''

        self._t_wake_detected = None
        self._t_active_entered = None
        self._t_mic_ready = None
        self._t_speech_detected = None
        self._t_user_started = None
        self._t_stt_started = None
        self._t_stt_first = None
        self._t_stt_transcript = None
        self._t_speech_ended = None
        self._t_user_stopped = None
        self._t_turn_finalized = None
        self._t_gemini_send = None
        self._t_audio_sent = None
        self._t_gemini_first_token = None
        self._t_first_byte = None
        self._t_tts_started = None
        self._t_playback_started = None

    def mark_wake_detected(self, t: Optional[float]=None):
        '''T0: Wake word detected.'''

        if self._t_wake_detected is None:
            self._t_wake_detected = t if t is not None else time.perf_counter()

    def mark_active_entered(self, t: Optional[float]=None):
        '''T1: Transition from Standby to Active entered.'''

        if self._t_active_entered is None:
            self._t_active_entered = t if t is not None else time.perf_counter()

    def mark_mic_ready(self, t: Optional[float]=None):
        '''T2: Mic stream open and ready for live user input.'''

        if self._t_mic_ready is None:
            self._t_mic_ready = t if t is not None else time.perf_counter()

    def mark_user_started(self, t: Optional[float]=None):
        '''T3: First speech frame / VAD triggers speech detection.'''

        if self._t_speech_detected is None:
            now = t if t is not None else time.perf_counter()
            self._t_speech_detected = now
            self._t_user_started = now

    def mark_stt_started(self, t: Optional[float]=None):
        if self._t_stt_started is None:
            self._t_stt_started = t if t is not None else time.perf_counter()

    def mark_stt_first(self, t: Optional[float]=None):
        '''T4: First interim/live transcript arrives.'''

        if self._t_stt_first is None:
            now = t if t is not None else time.perf_counter()
            self._t_stt_first = now
            self._t_stt_transcript = now

    def mark_user_stopped(self, t: Optional[float]=None):
        '''T5: Silence hangover completes, user finished speaking.'''

        if self._t_speech_ended is None:
            now = t if t is not None else time.perf_counter()
            self._t_speech_ended = now
            self._t_user_stopped = now

    def mark_turn_finalized(self, t: Optional[float]=None):
        '''T6: STT speech-to-text finalized into single definitive transcript.'''

        if self._t_turn_finalized is None:
            self._t_turn_finalized = t if t is not None else time.perf_counter()

    def mark_audio_sent(self, t: Optional[float]=None):
        '''T7: Final audio frame / end-of-turn marker dispatched to AI backend.'''

        if self._t_gemini_send is None:
            now = t if t is not None else time.perf_counter()
            self._t_gemini_send = now
            self._t_audio_sent = now

    def mark_first_byte(self, t: Optional[float]=None):
        '''T8: First byte / first model audio chunk received from AI engine.'''

        if self._t_gemini_first_token is None:
            now = t if t is not None else time.perf_counter()
            self._t_gemini_first_token = now
            self._t_first_byte = now

    def mark_tts_started(self, t: Optional[float]=None):
        '''T9: Audio synthesis ready or stream decoded.'''

        if self._t_tts_started is None:
            self._t_tts_started = t if t is not None else time.perf_counter()

    def mark_playback_started(self, t: Optional[float]=None):
        '''T10: Speaker begins playing audio stream.'''

        if self._t_playback_started is None:
            self._t_playback_started = t if t is not None else time.perf_counter()
            self._finalize_turn_metrics()

    def _finalize_turn_metrics(self):
        '''Compute stage deltas, record to rolling stats, and emit log.'''

        vad_hangover = 0.0
        turn_finalized = 0.0
        network_model = 0.0
        playback_buffer = 0.0
        total_perceived = 0.0
        if self._t_speech_ended and self._t_audio_sent and self._t_audio_sent >= self._t_speech_ended:
            vad_hangover = (self._t_audio_sent - self._t_speech_ended) * 1000.0
            self.history_vad_hangover.append(vad_hangover)
        if self._t_speech_ended and self._t_turn_finalized and self._t_turn_finalized >= self._t_speech_ended:
            turn_finalized = (self._t_turn_finalized - self._t_speech_ended) * 1000.0
            self.history_turn_finalized.append(turn_finalized)
        if self._t_audio_sent and self._t_gemini_first_token and self._t_gemini_first_token >= self._t_audio_sent:
            network_model = (self._t_gemini_first_token - self._t_audio_sent) * 1000.0
            self.history_network_model.append(network_model)
        if self._t_gemini_first_token and self._t_playback_started and self._t_playback_started >= self._t_gemini_first_token:
            playback_buffer = (self._t_playback_started - self._t_gemini_first_token) * 1000.0
            self.history_playback_buffer.append(playback_buffer)
        base_t = self._t_speech_ended or self._t_audio_sent
        if base_t and self._t_playback_started and self._t_playback_started >= base_t:
            total_perceived = (self._t_playback_started - base_t) * 1000.0
            self.history_total_perceived.append(total_perceived)
        self.turns_completed += 1
        if self.log_each_turn:
            log.info(f'⚡ [LATENCY] TTFA: {total_perceived:5.1f}ms | Net/Model: {network_model:5.1f}ms | Buffer: {playback_buffer:5.1f}ms | Turn: {self.current_turn_id}')

    def report(self) -> str:
        '''Returns structured string latency summary.'''

        def avg(q):
            if q:
                return sum(q) / len(q)
            return 0.0

        return f'=== Latency Report ({self.turns_completed} turns) ===\n  Avg TTFA (Perceived): {avg(self.history_total_perceived):6.1f} ms\n  Avg Network + Model:  {avg(self.history_network_model):6.1f} ms\n  Avg Playback Buffer:  {avg(self.history_playback_buffer):6.1f} ms\n=========================================='


_default_tracker: Optional[LatencyTracker] = None

def get_latency_tracker() -> LatencyTracker:
    global _default_tracker
    if _default_tracker is None:
        _default_tracker = LatencyTracker()
    return _default_tracker

