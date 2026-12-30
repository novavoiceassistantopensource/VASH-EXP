'''
core/voice/capture.py — Unified Low-Latency Microphone Stream & VAD Engine with Hybrid Vosk Wake-Word Support.
'''

import time
import base64
import logging
import threading
import asyncio
import queue
from collections import deque
from typing import Optional, Any
import numpy as np
import sounddevice as sd
from shared.constants import DEFAULT_SAMPLE_RATE, SILENT_PCM_40MS
from core.bridge.emitters import safe_bridge_emit
from core.voice.filter import bandpass_filter
from core.voice.neural_vad import HybridVAD
from core.context.session_context import get_session, VoiceState
from core.logging.latency_tracker import LatencyTracker
log = logging.getLogger('Core.Voice.Capture')

class MicCapture:
    '''
    Unified high-performance microphone stream and speech detection engine.
    '''

    def __init__(self, loop: Optional[asyncio.AbstractEventLoop]=None, speaker: Any=None, latency_tracker: Optional[LatencyTracker]=None):
        self._loop = loop
        self._speaker = speaker
        self.latency_tracker = latency_tracker
        self._q = asyncio.Queue(maxsize=100)
        self._stream = None
        self._sent = 0
        self._muted = 0
        self._silent = 0
        self._active_device_name = ''
        self._preferred_device_id = None
        self.response_in_progress = False
        self._active_rate = DEFAULT_SAMPLE_RATE
        self._active_channels = 1
        self._noise_floor = 60.0
        self._speech_start_threshold = 220.0
        self._speech_sustain_threshold = 140.0
        self._speech_active = False
        self._consecutive_speech = 0
        self._hangover_frames = 0
        self._hangover_limit = 20
        self._preroll_buffer = deque(maxlen=8)
        self._last_barge_in_time = 0.0
        self._raw_queue = queue.Queue(maxsize=200)
        self._worker_thread = None
        self._running = False
        self._neural_vad = HybridVAD(sample_rate=DEFAULT_SAMPLE_RATE)
        self._standby_speech_frames = []
        self._start_worker()
        log.info('🎙️ MicCapture Engine initialized (16kHz continuous stream + Hybrid VAD + Dual Wake Engine)')

    def _start_worker(self):
        self._running = True
        self._worker_thread = threading.Thread(target=self._process_loop, daemon=True, name='MicWorker')
        self._worker_thread.start()

    def _audio_callback(self, indata, frames, time_info, status):
        '''Ultra-fast PortAudio callback pushing bytes into worker queue (<0.01ms).'''

        if not self._running:
            return
        raw_bytes = bytes(indata)
        try:
            self._raw_queue.put_nowait(raw_bytes)
            return
        except queue.Full:
            return

    def _process_loop(self):
        '''Worker thread processing raw audio, filter, RMS, VAD, Vosk wake-word, and barge-in.'''

        session = get_session()
        while self._running:
            try:
                raw_bytes = self._raw_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if getattr(session, 'mic_paused', False):
                    self._preroll_buffer.clear()
                    self._consecutive_speech = 0
                    self._hangover_frames = 0
                    self._speech_active = False
                    self.drain_queue()
                    safe_bridge_emit('micEnergy', 0.0)
                    safe_bridge_emit('mouthUpdate', 0.0)
                    continue
            except Exception as ex:
                log.debug(f'Audio processing worker note: {ex}')
                try:
                    filtered_bytes = bandpass_filter(raw_bytes)
                    samples = np.frombuffer(filtered_bytes, dtype=np.int16)
                    if len(samples) == 0:
                        continue
                except Exception as ex:
                    log.debug(f'Audio processing worker note: {ex}')
            try:
                rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
                if not self._speech_active and rms > 0.0:
                    self._noise_floor = 0.98 * self._noise_floor + 0.02 * min(rms, 300.0)
                    self._speech_start_threshold = max(200.0, self._noise_floor * 2.8)
                    self._speech_sustain_threshold = max(120.0, self._noise_floor * 1.6)
                scale = min(1.0, (rms / 2500.0) ** 0.65) if rms >= 40.0 else 0.0
                safe_bridge_emit('micEnergy', float(scale))
                rms_is_speech = rms >= (self._speech_sustain_threshold if self._speech_active else self._speech_start_threshold)
                vad_speech = self._neural_vad.evaluate(samples, rms_is_speech)
                if getattr(session, 'is_in_standby', False) and session.wake_detector:
                    if not getattr(session, 'mic_paused', False):
                        detected, trailing = session.wake_detector.process_audio(filtered_bytes)
                        if vad_speech:
                            self._standby_speech_frames.append(filtered_bytes)
                            if len(self._standby_speech_frames) > 150:
                                self._standby_speech_frames.pop(0)
                        elif self._standby_speech_frames:
                            speech_bytes = b''.join(self._standby_speech_frames)
                            self._standby_speech_frames.clear()
                            if not detected:
                                detected, trailing = session.wake_detector.process_utterance(speech_bytes)
                        if detected:
                            self._standby_speech_frames.clear()
                            log.info(f"🎙️ [WAKE-WORD] Real-Time Wake Word detected! Trailing: '{trailing}'")
                            session.is_in_standby = False
                            session.last_interaction_time = time.time()
                            safe_bridge_emit('edgeGlowState', 'waking')
                            safe_bridge_emit('wakeState', 'active')
                            session.transition_to(VoiceState.WAKE_WORD, reason=f'Wake word detected: {trailing}')
                            session.transition_to(VoiceState.LISTENING, reason='Wake word activated, ready for interaction')
                            target_loop = self._loop or getattr(session, 'session_loop', None)
                            if target_loop and target_loop.is_running() and session.gemini_session:
                                if trailing and len(trailing.strip()) > 2:
                                    log.info(f"⚡ [WAKE-WORD] Sending trailing command to Gemini Live: '{trailing}'")
                                    asyncio.run_coroutine_threadsafe(session.gemini_session.send_text(trailing), target_loop)
                                else:
                                    agent_n = os.environ.get('AGENT_NAME') or os.environ.get('ASSISTANT_NAME') or 'Assistant'
                                    user_n = os.environ.get('USER_NAME') or 'Sir'
                                    log.info(f'⚡ [WAKE-WORD] Triggering prompt acknowledgement for {agent_n}...')
                                    wake_prompt = f"[WAKE-WORD DETECTED] User ne aapko '{agent_n}' bolkar bulaya hai. Turant warm, respectful, active tone me ek hi concise sentence me boliye: 'Yes {user_n}, main kaise help karu aapki?'"
                                    asyncio.run_coroutine_threadsafe(session.gemini_session.send_text(wake_prompt), target_loop)
                    continue
            except Exception as ex:
                log.debug(f'Audio processing worker note: {ex}')
            try:
                now = time.time()
                is_speaker_active = self._speaker and self._speaker.is_active() or getattr(session, 'assistant_turn_active', False)
                is_echo_guarded = now < getattr(session, 'gate_echo_guard_until', 0.0)
                if is_speaker_active or is_echo_guarded:
                    self._preroll_buffer.clear()
                    self._consecutive_speech = 0
                    self._hangover_frames = 0
                    self._speech_active = False
                    self.drain_queue()
                    continue
            except Exception as ex:
                log.debug(f'Audio processing worker note: {ex}')
            try:
                if vad_speech:
                    self._consecutive_speech += 1
                    self._hangover_frames = 0
                    session.last_interaction_time = time.time()
                    if not self._speech_active and self._consecutive_speech >= 2:
                        self._speech_active = True
                        if self.latency_tracker:
                            self.latency_tracker.mark_user_started()
                        session.transition_to(VoiceState.USER_SPEAKING, reason='user speech detected')
                else:
                    self._consecutive_speech = 0
                    if self._speech_active:
                        self._hangover_frames += 1
                        if self._hangover_frames >= self._hangover_limit:
                            self._speech_active = False
                            if self.latency_tracker:
                                self.latency_tracker.mark_user_stopped()
                            session.transition_to(VoiceState.PROCESSING, reason='silence hangover expired')
                if not getattr(session, 'mic_paused', False):
                    if self._speech_active or self._hangover_frames > 0:
                        while self._preroll_buffer:
                            old_f = self._preroll_buffer.popleft()
                            self._push_to_async_queue(old_f)
                        self._push_to_async_queue(filtered_bytes)
                    else:
                        self._preroll_buffer.append(filtered_bytes)
            except Exception as ex:
                log.debug(f'Audio processing worker note: {ex}')

    def drain_queue(self):
        '''Purges any pending mic frames in the async queue.'''

        try:
            while not self._raw_queue.empty():
                self._raw_queue.get_nowait()
        except Exception:
            pass
        target_loop = self._loop or getattr(get_session(), 'session_loop', None)
        if target_loop:
            if target_loop.is_running():
                try:
                    while not self._q.empty():
                        self._q.get_nowait()
                except Exception:
                    return

    def _push_to_async_queue(self, audio_bytes: bytes):
        target_loop = self._loop or getattr(get_session(), 'session_loop', None)
        if target_loop:
            if target_loop.is_running():
                try:
                    target_loop.call_soon_threadsafe(
                    lambda b=audio_bytes: (
                        self._q.get_nowait() if self._q.full() else None,
                        self._q.put_nowait(b),
                    )
                )
                except Exception:
                    pass

    async def get_frame(self) -> bytes:
        '''Async generator consumer for Gemini Live audio streaming.'''

        return await self._q.get()

    def start(self):
        try:
            self._stream = sd.RawInputStream(samplerate=self._active_rate, channels=self._active_channels, dtype='int16', blocksize=int(self._active_rate * 0.02), callback=self._audio_callback)
            self._stream.start()
            log.info('🎙️ Microphone capture stream started.')
            return
        except Exception as e:
            log.error(f'Failed to open microphone stream: {e}')

    def pause(self):
        session = get_session()
        session.mic_paused = True
        self._speech_active = False
        self._preroll_buffer.clear()
        self._consecutive_speech = 0
        self._hangover_frames = 0
        self.drain_queue()
        safe_bridge_emit('micChanged', False)
        safe_bridge_emit('micEnergy', 0.0)
        safe_bridge_emit('mouthUpdate', 0.0)
        log.info('🎙️ Microphone paused (Muted).')

    def resume(self):
        session = get_session()
        session.mic_paused = False
        self._preroll_buffer.clear()
        self._consecutive_speech = 0
        self._hangover_frames = 0
        self.drain_queue()
        safe_bridge_emit('micChanged', True)
        log.info('🎙️ Microphone resumed (Live).')

    def stop(self):
        self.pause()

    def switch_to_device(self, device_id: int):
        '''Switches the microphone input stream to a different sounddevice device index.'''

        try:
            device_id = int(device_id)
            self._preferred_device_id = device_id
            devices = sd.query_devices()
            if 0 <= device_id < len(devices):
                self._active_device_name = devices[device_id].get('name', '')
                log.info(f'🎙️ Switching microphone to device [{device_id}]: {self._active_device_name}')
            if self._stream:
                pass
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            else:
                self._stream = None
                self._stream = sd.RawInputStream(samplerate=self._active_rate, channels=self._active_channels, dtype='int16', blocksize=int(self._active_rate * 0.02), device=device_id, callback=self._audio_callback)
                self._stream.start()
                log.info(f'🎙️ Microphone stream successfully switched to device [{device_id}].')
        except Exception as e:
            log.error(f'Failed to switch microphone device to [{device_id}]: {e}')
            self.start()

    def close(self):
        self._running = False
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


