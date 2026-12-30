'''
core/voice/filter.py — Butterworth bandpass filter and audio noise suppression for speech recognition.
'''

import numpy as np
LOWCUT = 120.0
HIGHCUT = 7500.0
FS = 16000.0
ORDER = 4
_b_coeff = None
_a_coeff = None
_zi_cached = None

def _get_filter_coeffs():
    global _b_coeff, _a_coeff, _zi_cached
    if _b_coeff is None:
        try:
            from scipy.signal import butter, lfilter_zi
            nyq = 0.5 * FS
            low = max(0.01, min(LOWCUT / nyq, 0.99))
            high = max(0.01, min(HIGHCUT / nyq, 0.99))
            _b_coeff, _a_coeff = butter(ORDER, [low, high], btype='band')
            _zi_cached = lfilter_zi(_b_coeff, _a_coeff)
        except Exception:
            _b_coeff, _a_coeff = None, None
        return _b_coeff, _a_coeff
        return _b_coeff, _a_coeff
    return _b_coeff, _a_coeff

def bandpass_filter(audio_bytes: bytes) -> bytes:
    '''Applies Butterworth bandpass filter to PCM 16-bit audio bytes.'''

    b, a = _get_filter_coeffs()
    if b is None or a is None:
        return audio_bytes
    try:
        from scipy.signal import lfilter
        data = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
        filtered, _ = lfilter(b, a, data, zi=_zi_cached * data[0])
        return np.clip(filtered, -32768, 32767).astype(np.int16).tobytes()
    except Exception:
        return audio_bytes

