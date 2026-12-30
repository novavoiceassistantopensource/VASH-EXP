'''
core/computer/screen.py — High-performance multi-monitor screen capture and metrics using mss, Pillow, and headless fallbacks.
'''

import os
import logging
from typing import (Dict, List, Tuple, Optional, Any)
from PIL import Image, ImageDraw
import mss
log = logging.getLogger('Core.Computer.Screen')

class ScreenController:
    '''Manages multi-monitor dimensions, DPI metrics, and screen captures with headless fallback.'''

    def __init__(self):
        try:
            self._sct = mss.MSS()
        except Exception as e:
            log.debug(f'mss initialization note: {e}')
            self._sct = None
            self._last_valid_frame = None
            return
        self._last_valid_frame = None

    def get_screen_dimensions(self) -> Tuple[int, int]:
        '''Returns primary monitor (width, height).'''

        try:
            if self._sct:
                monitors = self._sct.monitors
                if len(monitors) > 1:
                    return monitors[1]['width'], monitors[1]['height']
                return monitors[0]['width'], monitors[0]['height']
        except Exception:
            pass
        try:
            import win32api
            import win32con
            w = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
            h = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
            if w > 0 and h > 0:
                return int(w), int(h)
        except Exception:
            pass
        return (1920, 1080)

    def get_monitors(self) -> List[Dict[str, Any]]:
        '''Returns details for all detected monitors.'''

        try:
            if self._sct:
                results = []
                for idx, m in enumerate(self._sct.monitors):
                    if idx == 0:
                        if len(self._sct.monitors) > 1:
                            continue
                    results.append({'id': idx, 'left': m['left'], 'top': m['top'], 'width': m['width'], 'height': m['height'], 'is_primary': idx == 1})
                if results:
                    return results
        except Exception as e:
            log.debug(f'Failed to get monitors from mss: {e}')
        w, h = self.get_screen_dimensions()
        return [{'id': 1, 'left': 0, 'top': 0, 'width': w, 'height': h, 'is_primary': True}]

    def screenshot(self, monitor_idx: int=1, save_path: Optional[str]=None) -> Image.Image:
        '''
        Captures screenshot of specified monitor.
        Gracefully falls back to cached image or placeholder if Windows desktop station is locked/headless.
        '''

        if self._sct:
            try:
                monitors = self._sct.monitors
                idx = monitor_idx if 0 <= monitor_idx < len(monitors) else 1
                sct_img = self._sct.grab(monitors[idx])
                img = Image.frombytes('RGB', sct_img.size, sct_img.bgra, 'raw', 'BGRX')
                self._last_valid_frame = img
                if save_path:
                    os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
                    img.save(save_path)
                return
            except Exception as e:
                log.debug(f'mss grab failed: {e}')
        try:
            import pyautogui
            img = pyautogui.screenshot()
            self._last_valid_frame = img
            if save_path:
                os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
                img.save(save_path)
        except Exception as e:
            log.debug(f'pyautogui screenshot failed: {e}')
        return img

    def screenshot_region(self, left: int, top: int, width: int, height: int, save_path: Optional[str]=None) -> Image.Image:
        '''
        Captures specific bounding region.
        '''

        w, h = int(width), int(height)
        if self._sct:
            try:
                bbox = {'left': int(left), 'top': int(top), 'width': w, 'height': h}
                sct_img = self._sct.grab(bbox)
                img = Image.frombytes('RGB', sct_img.size, sct_img.bgra, 'raw', 'BGRX')
                if save_path:
                    os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
                    img.save(save_path)
                return
            except Exception as e:
                log.debug(f'mss region grab failed: {e}')
        full = self.screenshot()
        cropped = full.crop((left, top, left + w, top + h))
        if save_path:
            os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
            cropped.save(save_path)
        return cropped


