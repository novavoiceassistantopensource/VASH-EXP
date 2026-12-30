'''
core/voice/neural_vad.py — Hybrid Voice Activity Detection (WebRTC VAD + Fast RMS fallback)
Lightweight native implementation with zero PyTorch dependency.
'''

import logging
import numpy as np
log = logging.getLogger('Core.Voice.VAD')

class HybridVAD:
    '''
    Hybrid Voice Activity Detector combining dynamic energy (RMS) gating with
    WebRTC VAD for fast, lightweight speech detection without false triggers.
    '''

    def __init__(self, sample_rate: int=16000, neural_threshold: float=0.5, aggressiveness: int=2):
        self.sample_rate = sample_rate
        self.neural_threshold = neural_threshold
        self.aggressiveness = aggressiveness
        self.vad = None
        self._is_vad_active = False
        self._init_vad()

    def _init_vad(self):
        try:
            import webrtcvad
            self.vad = webrtcvad.Vad(int(self.aggressiveness))
            self._is_vad_active = True
            log.info(f'🎙️ WebRTC VAD initialized successfully (Level {self.aggressiveness}).')
            return
        except Exception as e:
            self.vad = None
            self._is_vad_active = False
            log.warning(f'⚠️ WebRTC VAD not available ({e}). Falling back to RMS-only VAD.')

    @property
    def is_neural_active(self) -> bool:
        return self._is_vad_active

    def reset(self):
        pass

    def evaluate(self, filtered_pcm: np.ndarray, rms_is_speech: bool) -> bool:
        '''
        Evaluate whether the audio chunk contains speech.
        Combines RMS energy threshold with WebRTC VAD frame analysis.
        '''

        if not self._is_vad_active or self.vad is None:
            return bool(rms_is_speech)
        if not rms_is_speech:
            return False
        try:
            if filtered_pcm.dtype != np.int16:
                pcm_data = np.clip(filtered_pcm, -32768, 32767).astype(np.int16).tobytes()
            else:
                pcm_data = filtered_pcm.tobytes()
            frame_size = int(self.sample_rate * 0.02) * 2
            num_frames = len(pcm_data) // frame_size
            if num_frames == 0:
                return bool(rms_is_speech)
            for i in range(num_frames):
                frame = pcm_data[i * frame_size:(i + 1) * frame_size]
                if self.vad.is_speech(frame, self.sample_rate):
                    return True
        except Exception as e:
            log.debug(f'WebRTC VAD processing error: {e}')
            return bool(rms_is_speech)
        try:
            return False
        except Exception as e:
            log.debug(f'WebRTC VAD processing error: {e}')
            return bool(rms_is_speech)


WebRTCVAD = HybridVAD
