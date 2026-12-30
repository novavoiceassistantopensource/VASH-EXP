'''
core/perception/screen_monitor.py — Real-time screen capture, adaptive frame sampling,
perceptual change detection, and visual streaming to Gemini Live.
'''

import io
import time
import queue
import base64
import logging
import threading
import ctypes
from typing import (Optional, Dict, Any, List)
log = logging.getLogger('Core.Perception.ScreenMonitor')
try:
    from PIL import Image, ImageGrab
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    log.warning('PIL (Pillow) library not found. Screen monitoring requires Pillow.')
try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

class ScreenState:
    SCREEN_OFF = 'SCREEN_OFF'
    SCREEN_STARTING = 'SCREEN_STARTING'
    SCREEN_ACTIVE = 'SCREEN_ACTIVE'
    SCREEN_PAUSED = 'SCREEN_PAUSED'
    SCREEN_ERROR = 'SCREEN_ERROR'
    SCREEN_STOPPING = 'SCREEN_STOPPING'

class ScreenMonitor:
    '''
    Decoupled screen capture engine that streams adaptive visual frames
    to Gemini Live session via base64 JPEG mediaChunks.
    '''

    def __init__(self):
        self.state = ScreenState.SCREEN_OFF
        self.enabled = False
        self.selected_display = 1
        self.quality = 'HIGH'
        self.target_fps = 1.0
        self.change_threshold = 0.3
        self.frame_queue = queue.Queue(maxsize=5)
        self._worker_thread = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._lock = threading.Lock()
        self._last_frame_bytes = None
        self._last_frame_array = None
        self.captured_count = 0
        self.sent_count = 0
        self.skipped_count = 0
        self.last_change_score = 0.0
        self.last_capture_time = 0.0
        self.last_visual_latency_ms = 0.0

    def get_diagnostics(self) -> Dict[str, Any]:
        with self._lock:
            return {'state': self.state, 'enabled': self.enabled, 'display': self.selected_display, 'quality': self.quality, 'target_fps': self.target_fps, 'captured_count': self.captured_count, 'sent_count': self.sent_count, 'skipped_count': self.skipped_count, 'last_change_score': round(self.last_change_score, 2), 'last_visual_latency_ms': round(self.last_visual_latency_ms, 1)}

    def enumerate_displays(self) -> List[Dict[str, Any]]:
        displays = [{'id': 1, 'name': 'Primary Display', 'is_primary': True}]
        try:
            from win32api import EnumDisplayMonitors
            monitors = EnumDisplayMonitors()
            if len(monitors) > 1:
                displays = []
                for idx, mon in enumerate(monitors):
                    displays.append({'id': idx + 1, 'name': f'Display {idx + 1}', 'is_primary': idx == 0})
        except Exception:
            pass
        return displays

    def start(self, display_id: int=1, quality: str='MEDIUM'):
        with self._lock:
            if self.state in (ScreenState.SCREEN_ACTIVE, ScreenState.SCREEN_STARTING):
                return
            if not HAS_PIL:
                self.state = ScreenState.SCREEN_ERROR
                log.error('❌ PIL (Pillow) library missing. Cannot start screen monitor.')
                return
            self.enabled = True
            self.selected_display = display_id
            self.quality = quality
            self.state = ScreenState.SCREEN_STARTING
            self._stop_event.clear()
            self._pause_event.clear()
            while not self.frame_queue.empty():
                try:
                    self.frame_queue.get_nowait()
                except Exception:
                    break
            self._worker_thread = threading.Thread(target=self._capture_worker, name='Screen-Realtime-Worker', daemon=True)
            self._worker_thread.start()
            log.info(f'🖥️ Screen monitor started (Display={display_id}, Quality={quality}, TargetFPS={self.target_fps}).')

    def stop(self):
        with self._lock:
            if self.state == ScreenState.SCREEN_OFF:
                return
            self.enabled = False
            self.state = ScreenState.SCREEN_STOPPING
            self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.0)
        with self._lock:
            self.state = ScreenState.SCREEN_OFF
            log.info('🛑 Screen monitor stopped cleanly.')

    def pause(self):
        with self._lock:
            if self.state == ScreenState.SCREEN_ACTIVE:
                self._pause_event.set()
                self.state = ScreenState.SCREEN_PAUSED
                log.info('⏸️ Screen monitor paused.')

    def resume(self):
        with self._lock:
            if self.state == ScreenState.SCREEN_PAUSED:
                self._pause_event.clear()
                self.state = ScreenState.SCREEN_ACTIVE
                log.info('▶️ Screen monitor resumed.')

    def _get_target_resolution(self) -> tuple:
        if self.quality == 'LOW':
            return (1280, 720)
        if self.quality == 'MEDIUM':
            return (1600, 900)
        return (1920, 1080)

    def _attach_thread_desktop(self):
        '''Attaches current thread to interactive input desktop to prevent Windows access denied errors.'''

        try:
            user32 = ctypes.windll.user32
            hdesk = user32.OpenInputDesktop(0, False, 511)
            if hdesk:
                user32.SetThreadDesktop(hdesk)
                return
        except Exception:
            pass

    def _compute_change_score(self, new_img: Image.Image) -> float:
        if not HAS_NUMPY:
            return 10.0
        try:
            small_img = new_img.resize((64, 36)).convert('L')
            new_arr = np.asarray(small_img, dtype=np.float32)
            if self._last_frame_array is None:
                self._last_frame_array = new_arr
                return 100.0
            diff = np.abs(new_arr - self._last_frame_array)
            score = float(np.mean(diff))
            self._last_frame_array = new_arr
            return score
        except Exception as e:
            log.debug(f'Change detection error: {e}')
            return 10.0

    def _capture_worker(self):
        log.info('🖥️ [ScreenWorker] Started real-time desktop capture loop.')
        self._attach_thread_desktop()
        with self._lock:
            self.state = ScreenState.SCREEN_ACTIVE
        last_sent_time = 0.0
        while not self._stop_event.is_set():
            if self._pause_event.is_set():
                time.sleep(0.2)
                continue
            t_start = time.time()
            interval = 1.0 / max(0.2, self.target_fps)
            if t_start - last_sent_time < interval:
                time.sleep(0.05)
                continue
            try:
                self._attach_thread_desktop()
                img = ImageGrab.grab(all_screens=False)
                self.captured_count += 1
                res = self._get_target_resolution()
                img_resized = img.resize(res, Image.Resampling.BILINEAR)
                change_score = self._compute_change_score(img_resized)
                self.last_change_score = change_score
                if change_score < self.change_threshold and t_start - last_sent_time < 1.2:
                    self.skipped_count += 1
                    time.sleep(0.08)
                    continue
            except Exception as e:
                log.debug(f'Screen capture frame note: {e}')
                time.sleep(0.3)
            try:
                buf = io.BytesIO()
                img_resized.save(buf, format='JPEG', quality=80, optimize=True)
                b64_jpeg = base64.b64encode(buf.getvalue()).decode('ascii')
                if self.frame_queue.full():
                    pass
                try:
                    self.frame_queue.get_nowait()
                except Exception:
                    pass
                else:
                    self.frame_queue.put(b64_jpeg)
                    self.sent_count += 1
                    last_sent_time = t_start
                    self.last_visual_latency_ms = (time.time() - t_start) * 1000.0
            except Exception as e:
                log.debug(f'Screen capture frame note: {e}')
                time.sleep(0.3)
        with self._lock:
            self.state = ScreenState.SCREEN_OFF
        log.info('🖥️ [ScreenWorker] Stopped cleanly.')

    def push_immediate_frame(self) -> Optional[str]:
        '''
        Instantly captures the current screen, encodes it as JPEG base64,
        and pushes it immediately to the front of frame_queue so Gemini Live
        receives the exact post-action screen state without any delay.
        '''

        if not HAS_PIL:
            return
        try:
            self._attach_thread_desktop()
            img = ImageGrab.grab(all_screens=False)
            res = self._get_target_resolution()
            img_resized = img.resize(res, Image.Resampling.BILINEAR)
            buf = io.BytesIO()
            img_resized.save(buf, format='JPEG', quality=82, optimize=True)
            b64_jpeg = base64.b64encode(buf.getvalue()).decode('ascii')
            while self.frame_queue.full():
                pass
            try:
                self.frame_queue.get_nowait()
            except Exception:
                pass
            else:
                if self.frame_queue.full():
                    pass
                self.frame_queue.put(b64_jpeg)
                self.sent_count += 1
                log.info('🖥️ [ScreenMonitor] Pushed immediate post-action screen frame to Gemini vision feed.')
        except Exception as e:
            log.warning(f'Error in push_immediate_frame: {e}')
        return b64_jpeg


_screen_monitor_instance: Optional[ScreenMonitor] = None
_screen_lock = threading.Lock()

def get_screen_monitor() -> ScreenMonitor:
    global _screen_monitor_instance
    with _screen_lock:
        if _screen_monitor_instance is None:
            _screen_monitor_instance = ScreenMonitor()
        return _screen_monitor_instance

