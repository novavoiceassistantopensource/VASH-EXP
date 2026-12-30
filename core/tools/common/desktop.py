'''

Tools/desktop.py - Show Desktop, Align/Tile/Arrange Windows

'''

import ctypes
import win32gui
import win32con
import win32api
import time
import logging
log = logging.getLogger('MJ.desktop')
TOOL_NAME = 'show_desktop'
TOOL_PREFIX = 'desktop:'
IS_SILENT = False
TRIGGER_HINT = 'desktop dikhao, minimize karo, align window, tile windows, side by side set karo'

def show_desktop() -> str:
    try:
        import win32com.client
        shell = win32com.client.Dispatch('Shell.Application')
        shell.MinimizeAll()
    except Exception as e:
        try:
            VK_LWIN, VK_M, UP = 91, 77, 2
            kb = ctypes.windll.user32.keybd_event
            kb(VK_LWIN, 0, 0, 0)
            kb(VK_M, 0, 0, 0)
            kb(VK_M, 0, UP, 0)
            kb(VK_LWIN, 0, UP, 0)
        except Exception as kb_err:
            e = None
            del e
            return f'Desktop show karne me error aayi Boss: {e}'
    return 'Desktop show kar diya Boss.'

import pyautogui
from .gui_lock import gui_lock

def get_real_active_hwnd():
    hwnd = win32gui.GetForegroundWindow()
    while hwnd:
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd).lower()
            cls = win32gui.GetClassName(hwnd)
            is_assistant = any((x in title for x in ('eleven', 'mj assistant', 'localhost:', '127.0.0.1:', 'prompt_custom')))
            is_system = cls in ('Shell_TrayWnd', 'Progman', 'Button', 'Windows.UI.Core.CoreWindow', 'CabinetWClass') or title in ('start', 'program manager', 'settings')
            if not is_assistant and not is_system and title.strip():
                return hwnd
        hwnd = win32gui.GetWindow(hwnd, win32con.GW_HWNDNEXT)
    return win32gui.GetForegroundWindow()

def find_hwnd_by_title(query: str, timeout: float=0.0, retry_interval: float=0.5):
    query_clean = query.lower().replace(' ', '')
    if query_clean in ('active', 'current', 'this', 'activewindow', 'currentwindow', 'foreground', 'foregroundwindow', 'it'):
        return get_real_active_hwnd()
    start_time = time.time()
    while True:
        matches = []
        def callback(hwnd, extra):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd).replace('​', '').strip()
                if title:
                    title_clean = title.lower().replace(' ', '')
                    if title_clean in ('progman', 'start'):
                        return True
                    if query_clean in title_clean:
                        matches.append((hwnd, title))
                        return True
                    if 'vscode' in query_clean or 'visualstudio' in query_clean:
                        if 'visual studio code' in title.lower():
                            matches.append((hwnd, title))
                        return True
                    if 'chrome' in query_clean or 'browser' in query_clean or 'edge' in query_clean or 'msedge' in query_clean:
                        if 'chrome' in title.lower() or 'edge' in title.lower():
                            matches.append((hwnd, title))
                        return True
                    if 'spotify' in query_clean and 'spotify' in title.lower():
                        matches.append((hwnd, title))
            return True

        win32gui.EnumWindows(callback, None)
        if matches:
            log.info(f"find_hwnd_by_title query: '{query}' | matches: {matches}")
            return matches[0][0]
        if timeout <= 0 or time.time() - start_time >= timeout:
            return
        time.sleep(retry_interval)

def launch_app(app_name: str):
    '''Launch application by searching Start menu.'''

    try:
        log.info(f"Attempting to launch app: '{app_name}' via Start menu...")
        original_pos = pyautogui.position()
        pyautogui.press('win')
        time.sleep(1.0)
        pyautogui.typewrite(app_name, interval=0.1)
        time.sleep(1.0)
        pyautogui.press('enter')
        time.sleep(2.0)
    except Exception as e:
        log.error(f"Error launching app '{app_name}' in desktop tool: {e}")
    try:
        try:
            pyautogui.moveTo(original_pos.x, original_pos.y, duration=0.1)
            return
        except Exception:
            return
    except Exception as e:
        log.error(f"Error launching app '{app_name}' in desktop tool: {e}")

def align_window(hwnd, position: str) -> bool:
    try:
        if win32gui.IsIconic(hwnd) or win32gui.GetWindowPlacement(hwnd)[1] == win32con.SW_SHOWMAXIMIZED:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.15)
        monitor = win32api.MonitorFromPoint((0, 0))
        rect = win32api.GetMonitorInfo(monitor)['Work']
        left, top, right, bottom = rect
        work_width = right - left
        work_height = bottom - top
        pos = position.lower().strip()
        if pos == 'left':
            x, y, w, h = left, top, work_width // 2, work_height
        elif pos == 'right':
            x, y, w, h = left + work_width // 2, top, work_width // 2, work_height
        elif pos == 'top':
            x, y, w, h = left, top, work_width, work_height // 2
        elif pos == 'bottom':
            x, y, w, h = left, top + work_height // 2, work_width, work_height // 2
        elif pos == 'top_left':
            x, y, w, h = left, top, work_width // 2, work_height // 2
        elif pos == 'top_right':
            x, y, w, h = left + work_width // 2, top, work_width // 2, work_height // 2
        elif pos == 'bottom_left':
            x, y, w, h = left, top + work_height // 2, work_width // 2, work_height // 2
        elif pos == 'bottom_right':
            x, y, w, h = left + work_width // 2, top + work_height // 2, work_width // 2, work_height // 2
        else:
            return False
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, x, y, w, h, win32con.SWP_SHOWWINDOW)
        return True
    except Exception as e:
        log.error(f'Error aligning window: {e}', exc_info=True)
        return False

def minimize_all_except(target_hwnd):
    def callback(hwnd, extra):
        if hwnd != target_hwnd and win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd).strip()
            cls = win32gui.GetClassName(hwnd)
            if title and cls not in ('Shell_TrayWnd', 'Progman', 'Button', 'Windows.UI.Core.CoreWindow'):
                style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
                if style & win32con.WS_MINIMIZEBOX:
                    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        return True

    win32gui.EnumWindows(callback, None)

def run(query: str='') -> str:
    query = query.strip()
    with gui_lock:
        if not query:
            return show_desktop()
        parts = query.split('|')
        action = parts[0].strip().lower()
        if action == 'show':
            return show_desktop()
        if action == 'maximize':
            if len(parts) < 2:
                return 'Application name missing hai Boss.'
            target_name = parts[1].strip()
            hwnd = find_hwnd_by_title(target_name)
            if not hwnd:
                launch_app(target_name)
                hwnd = find_hwnd_by_title(target_name, timeout=8.0)
            if not hwnd:
                return f"Boss, matching window '{target_name}' nahi mili."
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            return f"Window '{target_name}' ko maximize kar diya hai Boss."
        if action == 'minimize':
            if len(parts) < 2:
                return 'Application name missing hai Boss.'
            target_name = parts[1].strip()
            hwnd = find_hwnd_by_title(target_name)
            if not hwnd:
                return f"Boss, matching window '{target_name}' nahi mili."
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            return f"Window '{target_name}' ko minimize kar diya hai Boss."
        if action == 'restore':
            if len(parts) < 2:
                return 'Application name missing hai Boss.'
            target_name = parts[1].strip()
            hwnd = find_hwnd_by_title(target_name)
            if not hwnd:
                launch_app(target_name)
                hwnd = find_hwnd_by_title(target_name, timeout=8.0)
            if not hwnd:
                return f"Boss, matching window '{target_name}' nahi mili."
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            return f"Window '{target_name}' ko restore kar diya hai Boss."
        if action == 'minimize_all_except':
            if len(parts) < 2:
                return 'Application name missing hai Boss.'
            target_name = parts[1].strip()
            hwnd = find_hwnd_by_title(target_name)
            if not hwnd:
                return f"Boss, matching window '{target_name}' nahi mili."
            minimize_all_except(hwnd)
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            return f"Boss, '{target_name}' ko chhodkar baki saare windows minimize kar diye hain."
        if action == 'align':
            if len(parts) < 3:
                return 'Application name ya alignment position missing hai Boss.'
            target_name = parts[1].strip()
            position = parts[2].strip().lower()
            hwnd = find_hwnd_by_title(target_name)
            if not hwnd:
                launch_app(target_name)
                hwnd = find_hwnd_by_title(target_name, timeout=8.0)
            if not hwnd:
                return f"Boss, matching window '{target_name}' nahi mili."
            if align_window(hwnd, position):
                return f"Boss, '{target_name}' ko screen ke '{position}' side par set kar diya hai."
            return f"Boss, '{target_name}' ko align karne me error aayi."
        if action == 'tile_side_by_side':
            if len(parts) < 3:
                return 'Dono application names specify kariye Boss.'
            app1_name = parts[1].strip()
            app2_name = parts[2].strip()
            hwnd1 = find_hwnd_by_title(app1_name)
            if not hwnd1:
                launch_app(app1_name)
                hwnd1 = find_hwnd_by_title(app1_name, timeout=8.0)
            hwnd2 = find_hwnd_by_title(app2_name)
            if not hwnd2:
                launch_app(app2_name)
                hwnd2 = find_hwnd_by_title(app2_name, timeout=8.0)
            if not hwnd1:
                return f"Boss, pahli application '{app1_name}' nahi mili."
            if not hwnd2:
                return f"Boss, dusri application '{app2_name}' nahi mili."
            success1 = align_window(hwnd1, 'left')
            success2 = align_window(hwnd2, 'right')
            if success1 and success2:
                return f"Boss, '{app1_name}' aur '{app2_name}' ko side-by-side tile kar diya hai."
            return f'Boss, side-by-side tiling partially fail hui (App1: {success1}, App2: {success2}).'
        if action == 'get_recent_activities':
            activities = get_recent_monitor_activities()
            if not activities:
                return 'Boss, recent active window details load nahi ho payi.'
            lines = ['Boss, aapki recent activities ye hain:']
            for idx, (ts, win) in enumerate(activities, 1):
                lines.append(f'{idx}. [{ts}] {win}')
            return '\n'.join(lines)
    return f"Boss, unknown desktop action: '{action}'."

def get_recent_monitor_activities(limit=5) -> list:
    import pathlib
    log_path = str(pathlib.Path(__file__).parent.parent.resolve() / 'activity_log.txt')
    try:
        import os
        if not os.path.exists(log_path):
            return []
        activities = []
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            if not line.startswith('['):
                continue
            if ']' not in line:
                continue
            if '|' not in line:
                continue
            ts_end = line.find(']')
            timestamp = line[1:ts_end]
            content = line[ts_end + 1:].strip()
            parts = content.split('|', 1)
            if len(parts) != 2:
                continue
            proc = parts[0].strip()
            title = parts[1].strip()
            activities.append((timestamp, title))
            if not len(activities) >= limit:
                continue
            return activities
    except Exception:
        return []
    return activities

