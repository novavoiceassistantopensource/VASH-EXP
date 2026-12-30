'''
core/computer/windows.py — Robust Windows API window manager using pywin32 and ctypes.
'''

import time
import logging
import ctypes
import win32gui
import win32con
import win32process
import psutil
from typing import (Dict, List, Optional, Any)
log = logging.getLogger('Core.Computer.Windows')
user32 = ctypes.windll.user32

class WindowController:
    '''Manages Windows top-level windows, focus, geometry, and state.'''

    @staticmethod
    def _force_foreground(hwnd: int) -> bool:
        '''Forces window to foreground even if Windows OS restricts focus stealing.'''

        try:
            if not win32gui.IsWindow(hwnd):
                return False
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            current_tid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[0]
            target_tid = win32process.GetWindowThreadProcessId(hwnd)[0]
            if current_tid != target_tid:
                user32.AttachThreadInput(current_tid, target_tid, True)
                user32.AllowSetForegroundWindow(win32process.GetWindowThreadProcessId(hwnd)[1])
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
                user32.AttachThreadInput(current_tid, target_tid, False)
            else:
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
            time.sleep(0.1)
        except Exception as e:
            log.debug(f'Force foreground exception on hwnd {hwnd}: {e}')
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                e = None
                del e
                return False
            return True
        return win32gui.GetForegroundWindow() == hwnd

    def get_active_window(self) -> Optional[Dict[str, Any]]:
        '''Returns details of the currently focused window.'''

        try:
            hwnd = win32gui.GetForegroundWindow()
            if not hwnd or not win32gui.IsWindow(hwnd):
                return
            return self.get_window_info(hwnd)
        except Exception as e:
            log.error(f'Failed to get active window: {e}')

    @staticmethod
    def _is_cloaked(hwnd: int) -> bool:
        '''Checks if window is cloaked by Windows OS (e.g. suspended UWP, virtual desktop).'''

        try:
            cloaked_val = ctypes.c_int(0)
            if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked_val), ctypes.sizeof(cloaked_val)) == 0:
                return bool(cloaked_val.value != 0)
        except Exception:
            pass
        return False

    def get_window_info(self, hwnd: int) -> Optional[Dict[str, Any]]:
        '''Returns metadata for specified HWND.'''

        try:
            if not win32gui.IsWindow(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).replace('​', '').strip()
            rect = win32gui.GetWindowRect(hwnd)
            x, y = rect[0], rect[1]
            w, h = rect[2] - rect[0], rect[3] - rect[1]
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            proc_name = 'unknown'
            try:
                proc = psutil.Process(pid)
                proc_name = proc.name()
            except Exception:
                pass
            else:
                is_minimized = bool(win32gui.IsIconic(hwnd))
                is_visible = bool(win32gui.IsWindowVisible(hwnd))
                fg_hwnd = win32gui.GetForegroundWindow()
                is_foreground = bool(hwnd == fg_hwnd)
                is_cloaked = self._is_cloaked(hwnd)
        except Exception as e:
            log.debug(f'Error fetching window info for {hwnd}: {e}')
        return {'hwnd': hwnd, 'title': title, 'process_name': proc_name, 'pid': pid, 'bounds': [x, y, w, h], 'minimized': is_minimized, 'visible': is_visible, 'is_foreground': is_foreground, 'is_active': is_foreground, 'is_cloaked': is_cloaked}

    def list_windows(self, include_invisible: bool=False) -> List[Dict[str, Any]]:
        '''Lists all desktop application windows, filtering out internal OS tray/ghost windows.'''

        results = []
        def enum_cb(hwnd, _):
            if not win32gui.IsWindow(hwnd):
                return True
            if not include_invisible and not win32gui.IsWindowVisible(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).replace('​', '').strip()
            if not title:
                return True
            cls_name = win32gui.GetClassName(hwnd)
            if cls_name in ('Shell_TrayWnd', 'Progman', 'WorkerW', 'Button', 'Windows.UI.Core.CoreWindow'):
                return True
            if title.lower() in ('program manager', 'start'):
                return True
            info = self.get_window_info(hwnd)
            if info:
                if not include_invisible:
                    if info.get('is_cloaked'):
                        return True
                    bounds = info.get('bounds', [0, 0, 0, 0])
                    if bounds[2] <= 0 or bounds[3] <= 0:
                        return True
                results.append(info)
            return True

        try:
            win32gui.EnumWindows(enum_cb, None)
        except Exception as e:
            log.debug(f'EnumWindows access exception (e.g. locked desktop or non-interactive session): {e}')
        results.sort(key=(lambda w: not w.get('is_foreground', False)))
        return results

    def find_window(self, query: str) -> Optional[Dict[str, Any]]:
        '''Finds window matching query by title or process name.'''

        q_lower = query.strip().lower()
        windows = self.list_windows()
        for w in windows:
            if q_lower != w['title'].lower():
                continue
            return w
        for w in windows:
            if q_lower not in w['title'].lower():
                continue
            return w
        for w in windows:
            if q_lower not in w['process_name'].lower():
                continue
            return w

    def focus_window(self, target: Any) -> bool:
        '''Focuses window specified by HWND int, window title, or query string.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            return self._force_foreground(hwnd)
        return False

    def minimize_window(self, target: Any) -> bool:
        '''Minimizes window.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            return True
        return False

    def maximize_window(self, target: Any) -> bool:
        '''Maximizes window.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            return True
        return False

    def restore_window(self, target: Any) -> bool:
        '''Restores window to normal geometry.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            return True
        return False

    def move_resize_window(self, target: Any, x: int, y: int, width: int, height: int) -> bool:
        '''Moves and resizes window.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            win32gui.MoveWindow(hwnd, int(x), int(y), int(width), int(height), True)
            return True
        return False

    def close_window(self, target: Any) -> bool:
        '''Closes window cleanly via WM_CLOSE.'''

        hwnd = target if isinstance(target, int) else None
        if hwnd is None and isinstance(target, str):
            w = self.find_window(target)
            if w:
                hwnd = w['hwnd']
        if hwnd:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            return True
        return False


