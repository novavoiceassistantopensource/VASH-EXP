'''

Tools/process.py - System Process and Active Window Manager for MJ

'''

import win32gui
import win32con
import psutil
import logging
import time
log = logging.getLogger('MJ.process')
TOOL_PREFIX = 'process:'
IS_SILENT = False
TRIGGER_HINT = 'active windows dikhao, close chrome, kill paint, kaunsa process load le raha hai'

def list_visible_windows() -> list[tuple[int, str]]:
    '''List window handles and titles of all visible user application windows.'''

    windows = []
    def callback(hwnd, extra):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd).replace('​', '').strip()
            if title:
                cls = win32gui.GetClassName(hwnd)
                if cls not in ('Shell_TrayWnd', 'Progman', 'Button', 'Windows.UI.Core.CoreWindow', 'CabinetWClass') and title.lower() not in ('start', 'program manager', 'settings'):
                    windows.append((hwnd, title))
        return True

    win32gui.EnumWindows(callback, None)
    return windows

def close_browser_tab(tab_title_query: str='') -> str:
    '''

    Tries to find a browser window (Edge, Chrome, Firefox, Opera, Brave),

    brings it to focus, cycles through its tabs to find one matching tab_title_query,

    and closes that tab using Ctrl+W.

    If tab_title_query is empty, closes the currently active browser tab (preventing closing MJ tab).

    '''

    tab_title_query = tab_title_query.strip().lower()
    windows = list_visible_windows()
    browser_windows = []
    for hwnd, title in windows:
        title_lower = title.lower()
        if 'google chrome' in title_lower or 'microsoft edge' in title_lower or 'firefox' in title_lower or 'brave' in title_lower or 'opera' in title_lower:
            browser_windows.append((hwnd, title))
    if not browser_windows:
        return
    import pyautogui
    orig_foreground_hwnd = win32gui.GetForegroundWindow()
    for hwnd, browser_title in browser_windows:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.3)
        except Exception:
            pass
        if not tab_title_query:
            current_title = win32gui.GetWindowText(win32gui.GetForegroundWindow()).replace('​', '').lower()
            if 'mj -' in current_title or 'mj assistant' in current_title or 'assistant' in current_title:
                return 'Boss, main active MJ tab ko close nahi kar sakta.'
            pyautogui.hotkey('ctrl', 'w')
            try:
                if orig_foreground_hwnd and win32gui.IsWindow(orig_foreground_hwnd):
                    win32gui.SetForegroundWindow(orig_foreground_hwnd)
            except Exception:
                pass
            return 'Boss, maine active browser tab ko close kar diya hai.'
        for attempt in range(15):
            current_title = win32gui.GetWindowText(win32gui.GetForegroundWindow()).replace('​', '').lower()
            if 'mj -' not in current_title:
                if 'mj assistant' in current_title or 'assistant' in current_title:
                    pyautogui.hotkey('ctrl', 'tab')
                    time.sleep(0.2)
                    continue
            if tab_title_query in current_title:
                pyautogui.hotkey('ctrl', 'w')
                log.info(f"Closed browser tab matching query '{tab_title_query}': '{current_title}'")
                try:
                    if orig_foreground_hwnd and win32gui.IsWindow(orig_foreground_hwnd):
                        win32gui.SetForegroundWindow(orig_foreground_hwnd)
                except Exception:
                    pass
                return f"Boss, maine browser me se '{tab_title_query}' tab ko close kar diya hai."
            pyautogui.hotkey('ctrl', 'tab')
            time.sleep(0.2)
            continue
        continue
    try:
        if orig_foreground_hwnd and win32gui.IsWindow(orig_foreground_hwnd):
            win32gui.SetForegroundWindow(orig_foreground_hwnd)
    except Exception:
        return

def close_window_by_title(title_query: str) -> str:
    '''Gracefully request target window to close using WM_CLOSE message.'''

    title_query = title_query.strip().lower()
    if not title_query:
        return 'Application title empty hai Boss.'
    clean_query = title_query
    for phrase in (' tab', ' window', ' close', ' kar', ' ko', ' ye', ' please', ' active', ' current', ' this'):
        clean_query = clean_query.replace(phrase, '')
    clean_query = clean_query.strip()
    if clean_query.endswith('.exe'):
        return kill_process_by_name(clean_query)
    windows = list_visible_windows()
    native_matches = []
    for hwnd, title in windows:
        title_lower = title.lower()
        if any((b in title_lower for b in ('google chrome', 'microsoft edge', 'firefox', 'brave', 'opera'))):
            continue
        if not clean_query:
            continue
        if clean_query in title_lower:
            native_matches.append((hwnd, title))
    if native_matches:
        closed = []
        for hwnd, title in native_matches:
            try:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                closed.append(title)
            except Exception as e:
                log.warning(f'Failed to close window {hwnd} ({title}): {e}')
                continue
        if closed:
            return f'Boss, maine in windows ko close karne ki request bhej di hai: {', '.join(closed)}'
    is_explicit_tab = 'tab' in title_query
    is_active_indicator = any((x in title_query for x in ('active', 'current', 'this', 'present', 'open', 'tab', 'ko', 'ye', 'close', 'kar'))) or clean_query == ''
    if is_explicit_tab or is_active_indicator or clean_query in ('active', 'current', 'this', 'present', 'open', 'tab', ''):
        is_generic = clean_query in ('active', 'current', 'this', 'present', 'open', 'tab', '')
        tab_result = close_browser_tab('' if is_generic else clean_query)
        if tab_result:
            return tab_result
    web_keywords = ['youtube', 'google', 'search', 'wikipedia', 'whatsapp', 'spotify', 'netflix', 'mail', 'gmail', 'facebook', 'github', 'chatgpt', 'instagram', 'twitter']
    if any((x in clean_query for x in web_keywords)):
        tab_result = close_browser_tab(clean_query)
        if tab_result:
            return tab_result
    matches = [w for w in windows if clean_query in w[1].lower()]
    if not matches:
        return f"Boss, '{title_query}' naam ki koi visible window nahi mili."
    closed = []
    for hwnd, title in matches:
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            closed.append(title)
        except Exception as e:
            log.warning(f'Failed to close window {hwnd} ({title}): {e}')
            continue
    if closed:
        return f'Boss, maine in windows ko close karne ki request bhej di hai: {', '.join(closed)}'
    return f"Boss, '{title_query}' windows ko close karne me error aayi."

def kill_process_by_name(name_query: str) -> str:
    '''Forcefully terminate processes matching target name query.'''

    name_query = name_query.strip().lower()
    if not name_query:
        return 'Process name empty hai Boss.'
    target_name = name_query if name_query.endswith('.exe') else f'{name_query}.exe'
    terminated_count = 0
    errors = []
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            p_name = proc.info['name']
            if p_name:
                if name_query in p_name.lower() or target_name == p_name.lower():
                    proc.kill()
                    terminated_count += 1
        except Exception as e:
            errors.append(str(e))
            continue
    if terminated_count > 0:
        return f"Boss, maine '{name_query}' ke {terminated_count} instances ko forcefully kill kar diya hai."
    if errors:
        return f'Boss, process kill karne me errors aayi: {', '.join(set(errors))}'
    return f"Boss, system par '{name_query}' name ka koi active process nahi mila."

def get_top_resource_consumers(limit: int=4) -> str:
    '''Identify top processes consuming the most system memory (RAM) and CPU.'''

    procs = []
    for proc in psutil.process_iter(['pid', 'name', 'memory_info']):
        try:
            proc.cpu_percent(interval=None)
        except Exception:
            continue
    time.sleep(0.15)
    for proc in psutil.process_iter(['pid', 'name', 'memory_info', 'cpu_percent']):
        try:
            cpu = proc.cpu_percent(interval=None)
            mem_info = proc.info['memory_info']
            mem_mb = mem_info.rss / 1048576 if mem_info else 0.0
            name = proc.info['name'] or 'Unknown'
            procs.append({'pid': proc.info['pid'], 'name': name, 'cpu': cpu, 'mem': mem_mb})
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    if not procs:
        return 'System processes read nahi ho paye Boss.'
    by_mem = sorted(procs, key=(lambda x: x['mem']), reverse=True)[:limit]
    lines = ['System Resource Usage Diagnostics Boss:']
    for i, p in enumerate(by_mem, 1):
        lines.append(f'{i}. Process: {p['name']} (PID: {p['pid']}) | RAM: {p['mem']:.1f} MB | CPU: {p['cpu']:.1f}%')
    return '\n'.join(lines)

def run(query: str='') -> str:
    query = query.strip()
    if not query:
        return "Process manager query empty hai Boss. Try 'list', 'close|WindowName', 'kill|ProcessName', or 'top'."
    parts = query.split('|')
    action = parts[0].strip().lower()
    if action == 'list':
        windows = list_visible_windows()
        if not windows:
            return 'Abhi screen par koi visible application windows nahi hain Boss.'
        lines = ['Active Windows Screen par:']
        for idx, (hwnd, title) in enumerate(windows, 1):
            lines.append(f'{idx}. {title}')
        return '\n'.join(lines)
    if action == 'close':
        if len(parts) < 2:
            return 'Window title specify kijiye jo close karni hai Boss.'
        return close_window_by_title(parts[1])
    if action == 'kill':
        if len(parts) < 2:
            return 'Process name specify kijiye jo kill karna hai Boss.'
        return kill_process_by_name(parts[1])
    if action in ('top', 'diagnose', 'resources'):
        return get_top_resource_consumers()
    return f"Unknown process action: '{action}'. Try 'list', 'close', 'kill', or 'top'."

