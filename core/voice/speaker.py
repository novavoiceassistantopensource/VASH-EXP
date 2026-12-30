'''
core/voice/speaker.py — 24kHz hardware-clocked playback, real-time lip-sync, and instant barge-in purge.
'''

import time
import base64
import logging
import threading
import sounddevice as sd
import numpy as np
from typing import Optional
from shared.constants import GEMINI_OUTPUT_SAMPLE_RATE
from core.bridge.emitters import safe_bridge_emit
from core.logging.latency_tracker import LatencyTracker
log = logging.getLogger('Core.Voice.Speaker')
BLOCK_SAMPLES = 512
BLOCK_BYTES = BLOCK_SAMPLES * 2

class Speaker:
    '''
    High-performance audio output engine using continuous PortAudio callbacks.
    Provides ultra-smooth playback, dynamic lip-sync mouth calculations,
    and instant buffer drainage on user interruption (barge-in).
    '''

    def __init__(self, latency_tracker: Optional[LatencyTracker]=None):
        self.latency_tracker = latency_tracker
        self._audio_buffer = bytearray()
        self._buffer_lock = threading.Lock()
        self._lock = self._buffer_lock
        self.stream = None
        self.is_playing = False
        self._speech_started_at = 0.0
        self._last_playback_duration = 0.0
        self._last_audio_played_time = 0.0
        self._preferred_device_id = None
        self._active_device_name = ''
        self._open_stream()
        log.info('🔊 Speaker initialized (24kHz RawOutputStream with instant barge-in purge)')

    @property
    def _buffer(self) -> bytearray:
        return self._audio_buffer

    def _audio_callback(self, outdata, frames, time_info, status):
        needed = frames * 2
        chunk = None
        with self._buffer_lock:
            buf_len = len(self._audio_buffer)
            if buf_len >= needed:
                chunk = bytes(self._audio_buffer[:needed])
                del self._audio_buffer[:needed]
            elif buf_len > 0:
                chunk = bytes(self._audio_buffer) + b'\x00' * (needed - buf_len)
                self._audio_buffer.clear()
        if chunk:
            outdata[:] = chunk
            self._last_audio_played_time = time.time()
            if not self.is_playing:
                self.is_playing = True
                self._speech_started_at = time.time()
                if self.latency_tracker:
                    self.latency_tracker.mark_playback_started()
                safe_bridge_emit('speakingState', True)
            try:
                samples = np.frombuffer(chunk, dtype=np.int16)
                if len(samples) > 0:
                    avg_amp = float(np.mean(np.abs(samples.astype(np.float32))))
                    scale = min(1.0, (avg_amp / 2200.0) ** 0.65) if avg_amp >= 60.0 else 0.0
                    safe_bridge_emit('mouthUpdate', float(scale))
                    return
            except Exception:
                pass
            return
        outdata[:] = b'\x00' * needed
        if self.is_playing:
            if time.time() - self._last_audio_played_time > 0.4:
                self.is_playing = False
                if self._speech_started_at > 0.0:
                    self._last_playback_duration = time.time() - self._speech_started_at
                    self._speech_started_at = 0.0
                safe_bridge_emit('speakingState', False)
                safe_bridge_emit('mouthUpdate', 0.0)
                try:
                    from core.context.session_context import get_session
                    get_session().gate_echo_guard_until = time.time() + 0.45
                except Exception:
                    return

    def _open_stream(self):
        try:
            self.stream = sd.RawOutputStream(samplerate=GEMINI_OUTPUT_SAMPLE_RATE, channels=1, dtype='int16', blocksize=BLOCK_SAMPLES, callback=self._audio_callback)
            self.stream.start()
            return
        except Exception as e:
            log.warning(f'RawOutputStream initialization failed ({e}). Attempting default stream fallback.')
            try:
                self.stream = sd.RawOutputStream(channels=1, dtype='int16', callback=self._audio_callback)
                self.stream.start()
            except Exception as e2:
                log.error(f'Speaker stream fatal fallback error: {e2}')
                self.stream = None
        e = None
        del e

    def play(self, audio_data: bytes):
        '''Append raw PCM bytes to playback buffer.'''

        if not audio_data:
            return
        with self._buffer_lock:
            self._audio_buffer.extend(audio_data)

    def clear(self):
        '''Purge playback buffer immediately on user barge-in.'''

        with self._buffer_lock:
            self._audio_buffer.clear()
        if self.is_playing:
            self.is_playing = False
            self._speech_started_at = 0.0
            safe_bridge_emit('speakingState', False)
            safe_bridge_emit('mouthUpdate', 0.0)

    def switch_to_device(self, device_id: int):
        '''Switches the speaker output stream to a different sounddevice device index.'''

        try:
            device_id = int(device_id)
            self._preferred_device_id = device_id
            devices = sd.query_devices()
            if 0 <= device_id < len(devices):
                self._active_device_name = devices[device_id].get('name', '')
                log.info(f'🔊 Switching speaker to device [{device_id}]: {self._active_device_name}')
            if self.stream:
                pass
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            else:
                self.stream = None
                self.stream = sd.RawOutputStream(samplerate=GEMINI_OUTPUT_SAMPLE_RATE, channels=1, dtype='int16', blocksize=BLOCK_SAMPLES, device=device_id, callback=self._audio_callback)
                self.stream.start()
                log.info(f'🔊 Speaker output stream successfully switched to device [{device_id}].')
        except Exception as e:
            log.error(f'Failed to switch speaker device to [{device_id}]: {e}')
            self._open_stream()

    def interrupt(self):
        '''Instant barge-in stop.'''

        self.clear()

    def is_active(self) -> bool:
        '''Returns True if audio is playing or queued in buffer.'''

        with self._buffer_lock:
            if len(self._audio_buffer) > 0:
                return True
        return time.time() - self._last_audio_played_time < 0.15

    def close(self):
        self.clear()
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None


