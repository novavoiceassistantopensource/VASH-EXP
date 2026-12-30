'''

Tools/spotify.py - Spotify Controller for MJ using GUI Automation

'''

import os
import win32gui
import win32process
import win32con
import psutil
import time
import pyautogui
import logging
import unicodedata
log = logging.getLogger('MJ.spotify')
TOOL_PREFIX = 'spotify:'
IS_SILENT = False
TRIGGER_HINT = 'spotify play, pause gaana, next song, previous track, kaunsa gaana chal raha hai, play song on spotify'
WM_APPCOMMAND = 793
APPCOMMAND_MEDIA_PLAY_PAUSE = 14
APPCOMMAND_MEDIA_NEXTTRACK = 11
APPCOMMAND_MEDIA_PREVIOUSTRACK = 12
APPCOMMAND_VOLUME_MUTE = 8
APPCOMMAND_VOLUME_DOWN = 9
APPCOMMAND_VOLUME_UP = 10

def normalize_text(s: str) -> str:
    s = ''.join((c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn'))
    s = s.lower()
    s = s.replace('oo', 'u')
    s = s.replace('ee', 'i')
    s = s.replace('aa', 'a')
    s = s.replace('y', 'i')
    return ''.join((c for c in s if c.isalnum()))

def is_song_matching(query: str, window_title: str) -> bool:
    q_norm = normalize_text(query)
    w_norm = normalize_text(window_title)
    if q_norm in w_norm:
        return True
    stop_words = {'mp3', 'play', 'song', 'music', 'track', 'video', 'spotify'}
    q_words = [normalize_text(w) for w in query.split()]
    q_words = [w for w in q_words if w in stop_words if len(w) >= 3]
    if not q_words:
        return False
    return all((w in w_norm for w in q_words))

def find_spotify_hwnd():
    spotify_pids = []
    for proc in psutil.process_iter(['pid', 'name']):
        if not proc.info['name']:
            continue
        if proc.info['name'].lower() == 'spotify.exe':
            spotify_pids.append(proc.info['pid'])
    if not spotify_pids:
        return
    found_hwnds = []
    def callback(hwnd, extra):
        cls = win32gui.GetClassName(hwnd)
        if cls == 'Chrome_WidgetWin_1':
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in spotify_pids:
                found_hwnds.append(hwnd)
        return True

    win32gui.EnumWindows(callback, None)
    if found_hwnds:
        return found_hwnds[0]

def is_spotify_running() -> bool:
    for proc in psutil.process_iter(['name']):
        if not proc.info['name']:
            continue
        if proc.info['name'].lower() == 'spotify.exe':
            return True
    return False

def open_spotify():
    import subprocess
    try:
        os.startfile('spotify:')
    except Exception:
        try:
            subprocess.Popen('start spotify:', shell=True)
        except Exception:
            return False
    return True

def force_foreground(hwnd):
    try:
        curr_fg = win32gui.GetForegroundWindow()
        if curr_fg == hwnd:
            return True
        fg_thread, _ = win32process.GetWindowThreadProcessId(curr_fg)
        target_thread, _ = win32process.GetWindowThreadProcessId(hwnd)
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
        if fg_thread != target_thread and fg_thread != 0:
            win32process.AttachThreadInput(target_thread, fg_thread, True)
            win32gui.SetForegroundWindow(hwnd)
            win32gui.SetActiveWindow(hwnd)
            win32process.AttachThreadInput(target_thread, fg_thread, False)
            return True
        win32gui.SetForegroundWindow(hwnd)
        win32gui.SetActiveWindow(hwnd)
    except Exception:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return False
    return True

def run(query: str='') -> str:
    query = query.strip()
    if not query:
        return 'Command query empty hai Boss.'
    parts = query.split('|')
    action = parts[0].strip().lower()
    if action in ('play', 'search', 'play_song') and len(parts) >= 2:
        song_name = parts[1].strip()
        if not song_name:
            return 'Song name missing hai.'
        was_running = is_spotify_running()
        if not was_running:
            open_spotify()
            log.info('Spotify launch kiya, wait kar raha hoon...')
        hwnd = None
        max_wait = 30 if not was_running else 12
        for _ in range(max_wait):
            hwnd = find_spotify_hwnd()
            if hwnd:
                break
            time.sleep(0.4)
        if not hwnd:
            return 'Spotify open toh kiya par window nahi mili.'
        force_foreground(hwnd)
        settle = 4.5 if not was_running else 1.5
        time.sleep(settle)
        pyautogui.PAUSE = 0.35
        initial_title = win32gui.GetWindowText(hwnd).strip()
        log.info(f"Initial Spotify title: '{initial_title}'")
        def attempt_play() -> bool:
            '''One full attempt: Ctrl+K → clear → type → Enter.

            Returns True if the window title changed to a real song.'''

            try:
                force_foreground(hwnd)
                time.sleep(0.6)
                pyautogui.press('escape')
                time.sleep(0.3)
                pyautogui.hotkey('ctrl', 'k')
                time.sleep(1.0)
                pyautogui.hotkey('ctrl', 'a')
                time.sleep(0.2)
                pyautogui.press('backspace')
                time.sleep(0.3)
                pyautogui.write(song_name, interval=0.06)
                time.sleep(2.0)
                pyautogui.press('enter')
                time.sleep(0.4)
                for step in range(17):
                    time.sleep(0.3)
                    title = win32gui.GetWindowText(hwnd).strip()
                    log.info(f"  Poll {step + 1}/17: '{title}'")
                    if title:
                        generic = {'', 'spotify', 'spotify free', 'spotify premium'}
                        if title.lower() not in generic and title != initial_title:
                            log.info(f"  ✅ Title changed → '{title}'")
                            return True
                        if not is_song_matching(song_name, title):
                            continue
                        log.info(f"  ✅ Song match → '{title}'")
                        return True
                return False
            except Exception as ex:
                log.warning(f'attempt_play error: {ex}')
                return False

        played = False
        for attempt in range(1, 4):
            log.info(f"Spotify play attempt {attempt}/3 for '{song_name}'")
            played = attempt_play()
            if played:
                break
            log.info(f'  Attempt {attempt} failed, retrying...')
            time.sleep(1.0)
        current_title = win32gui.GetWindowText(hwnd).strip()
        if played:
            return f"Spotify par '{current_title}' play ho gaya hai."
        return f"Spotify par '{song_name}' 3 tries ke baad bhi play nahi hua. Please manually search karo."
    if not is_spotify_running():
        if action in ('play', 'pause', 'resume', 'play_pause'):
            open_spotify()
            return 'Spotify open kar diya hai Boss, gaana play kar lijiye.'
        return 'Spotify abhi system par running nahi hai Boss.'
    hwnd = find_spotify_hwnd()
    if not hwnd:
        return 'Spotify window nahi mili Boss, check kariye ki app minimize to system tray toh nahi hai.'
    try:
        if action in ('play', 'pause', 'resume', 'play_pause'):
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_MEDIA_PLAY_PAUSE << 16)
            return 'Song playback toggle kar diya hai Boss.'
        if action == 'next':
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_MEDIA_NEXTTRACK << 16)
            return 'Next track play kar diya hai Boss.'
        if action in ('prev', 'previous'):
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_MEDIA_PREVIOUSTRACK << 16)
            return 'Previous track play kar diya hai Boss.'
        if action == 'mute':
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_VOLUME_MUTE << 16)
            return 'Spotify mute toggle kar diya hai.'
        if action == 'vol_up':
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_VOLUME_UP << 16)
            return 'Spotify volume badha diya hai.'
        if action == 'vol_down':
            win32gui.SendMessage(hwnd, WM_APPCOMMAND, 0, APPCOMMAND_VOLUME_DOWN << 16)
            return 'Spotify volume kam kar diya hai.'
        if action in ('get_current', 'what_is_playing', 'current_song', 'current'):
            title = win32gui.GetWindowText(hwnd)
            non_playing = ['spotify', 'spotify premium', 'spotify free']
            if title.lower() in non_playing:
                return 'Abhi koi gaana play nahi ho raha hai Boss.'
            return f"Abhi gaana chal raha hai: '{title}'"
        return f"Unknown Spotify action: '{action}'."
    except Exception as e:
        log.error(f'Spotify command failed: {e}', exc_info=True)
        return f'Spotify command failed: {e}'

