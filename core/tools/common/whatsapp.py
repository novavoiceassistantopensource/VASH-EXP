'''
Tools/whatsapp.py — Resilient WhatsApp Message & Call Automation Tool for MJ / Eleven

Exact proven WhatsApp automation workflow:
1. Launch / Focus WhatsApp Desktop
2. Esc x2 (clear overlays)
3. Ctrl + F (focus search bar)
4. Ctrl + A -> Backspace (clear existing text)
5. Paste contact name & wait 1.8s for search results to filter
6. Press Down Arrow (select matching chat)
7. Press Enter (open chat thread) & wait 1.5s
8. Click chat input pane to focus message box
9. Type / paste message
10. Press Enter to send
'''

import os
import re
import time
import logging
import subprocess
import win32gui
import win32con
import win32process
import ctypes
from typing import Tuple, Optional
import pyautogui
import pyperclip
log = logging.getLogger('MJ.whatsapp')
TOOL_PREFIX = 'whatsapp:'
IS_SILENT = False
TRIGGER_HINT = 'whatsapp:CONTACT|MESSAGE or whatsapp:CONTACT|voice or whatsapp:CONTACT|video'
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.1
PROHIBITED_WORDS = {'ma ki chut', 'bhen ke lode', 'mc', 'bsdk', 'cunt', 'dick', 'fuck', 'loda', 'slut', 'bitch', 'gandu', 'lauda', 'laude', 'lawde', 'pussy', 'raand', 'randi', 'saala', 'saale', 'whore', 'bhadwa', 'chinra', 'harami', 'kamina', 'asshole', 'bastard', 'chutiya', 'fucking', 'kameena', 'kaminey', 'bhanchod', 'bhenchod', 'bhosdika', 'bhosdike', 'gandmara', 'behanchod', 'chutiyapa', 'gandmarao', 'madarchod', 'motherfucker'}

def contains_profanity(text: str) -> bool:
    '''Check if the text contains any prohibited bad words.'''

    if not text:
        return False
    clean_text = text.lower()
    for symbol in ('.', ',', '!', '?', '*', '_', '~', '-', '+', '@', '#', '$', '%', '^', '&', '(', ')'):
        clean_text = clean_text.replace(symbol, ' ')
    words = clean_text.split()
    for bad_word in PROHIBITED_WORDS:
        if not bad_word:
            continue
        if bad_word in words:
            return True
        if len(bad_word) >= 4:
            for w in words:
                if bad_word in w:
                    return True
    return False

class WhatsAppSession:
    '''Maintains active state of WhatsApp Desktop session.'''

    def __init__(self):
        self.app_open = False
        self.active_contact = None
        self.active_chat = None
        self.message_box_focused = False
        self.draft_message = ''
        self.last_sent_message = ''
        self.last_action = None
        self.last_action_timestamp = 0
        self.hwnd = None

    def invalidate(self, reason: str=''):
        if reason:
            log.info(f'[WhatsAppSession] Context invalidated: {reason}')
        self.app_open = False
        self.active_contact = None
        self.active_chat = None
        self.message_box_focused = False
        self.draft_message = ''
        self.last_action = None
        self.hwnd = None

    def update_action(self, action_name: str, contact: str=None):
        self.last_action = action_name
        self.last_action_timestamp = time.time()
        if contact:
            self.active_contact = contact
            self.active_chat = contact


SESSION = WhatsAppSession()

def find_whatsapp_hwnd() -> int:
    '''Find the HWND of the native WhatsApp Desktop window.'''

    hwnd_found = None
    def callback(hwnd, extra):
        nonlocal hwnd_found
        if not (win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd)):
            return True
        cls = win32gui.GetClassName(hwnd)
        title = win32gui.GetWindowText(hwnd).strip()
        if cls == 'WinUIDesktopWin32WindowClass' and 'whatsapp' in title.lower():
            hwnd_found = hwnd
            return False
        if title.lower() == 'whatsapp' and cls not in ('Progman', 'WorkerW', 'Chrome_WidgetWin_1', 'MozillaWindowClass', 'Qt5QWindowIcon'):
            hwnd_found = hwnd
            return False
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            import psutil
            proc = psutil.Process(pid)
            if proc.name().lower() == 'whatsapp.exe' and cls != 'Windows.UI.Core.CoreWindow':
                rect = win32gui.GetWindowRect(hwnd)
                if rect[2] - rect[0] > 300 and rect[3] - rect[1] > 300:
                    hwnd_found = hwnd
                    return False
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        pass
    return hwnd_found or 0

def force_foreground(hwnd: int) -> bool:
    '''Bring the target window to the foreground securely using thread attachment and restore.'''

    if not hwnd or not win32gui.IsWindow(hwnd):
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        fg_hwnd = win32gui.GetForegroundWindow()
        cur_tid = win32process.GetWindowThreadProcessId(fg_hwnd)[0] if fg_hwnd else 0
        target_tid = win32process.GetWindowThreadProcessId(hwnd)[0]
        if cur_tid and cur_tid != target_tid:
            pass
        try:
            ctypes.windll.user32.AttachThreadInput(cur_tid, target_tid, True)
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
            win32gui.SetForegroundWindow(hwnd)
            win32gui.BringWindowToTop(hwnd)
            ctypes.windll.user32.AttachThreadInput(cur_tid, target_tid, False)
        except Exception:
            pass
    except Exception as e:
        log.warning(f'force_foreground exception on hwnd {hwnd}: {e}')
        return False
    try:
        try:
            ctypes.windll.user32.keybd_event(18, 0, 0, 0)
            win32gui.SetForegroundWindow(hwnd)
            ctypes.windll.user32.keybd_event(18, 0, 2, 0)
        except Exception:
            pass
    except Exception as e:
        log.warning(f'force_foreground exception on hwnd {hwnd}: {e}')
        return False
    time.sleep(0.2)
    return True

def get_dpi_scale_factor(hwnd: int) -> float:
    '''Get display scaling factor for DPI awareness (e.g. 1.0, 1.25, 1.5).'''

    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()
        dpi = user32.GetDpiForWindow(hwnd)
        if dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0

def wait_for_whatsapp_ready(timeout: float=10.0) -> tuple[int, str]:
    '''Launch WhatsApp Desktop and wait dynamically until active and focused.'''

    log.info('Launching WhatsApp Desktop...')
    try:
        os.startfile('whatsapp:')
    except Exception as e:
        log.warning(f'Failed to launch via protocol handler: {e}')
        try:
            subprocess.Popen('start whatsapp:', shell=True)
        except Exception:
            pass
    start_time = time.time()
    hwnd = None
    while time.time() - start_time < timeout:
        hwnd = find_whatsapp_hwnd()
        if hwnd and win32gui.IsWindow(hwnd) and force_foreground(hwnd):
            time.sleep(1.2)
            SESSION.hwnd = hwnd
            SESSION.app_open = True
            return hwnd, ''
        time.sleep(0.4)
    if hwnd:
        SESSION.hwnd = hwnd
        SESSION.app_open = True
        return hwnd, ''
    return (0, 'WhatsApp Desktop window could not be found. Make sure it is installed and configured.')

def safe_paste(text: str):
    '''Safely copy and paste text using clipboard to support Unicode characters.'''

    original_clipboard = pyperclip.paste()
    try:
        pyperclip.copy(text)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.25)
    finally:
        pyperclip.copy(original_clipboard)

def open_whatsapp(timeout: float=10.0) -> tuple[int, str]:
    return wait_for_whatsapp_ready(timeout=timeout)

def close_whatsapp() -> bool:
    hwnd = find_whatsapp_hwnd()
    if hwnd:
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass
    SESSION.invalidate('User requested close_whatsapp')
    return True

def minimize_whatsapp() -> bool:
    hwnd = SESSION.hwnd or find_whatsapp_hwnd()
    if hwnd and win32gui.IsWindow(hwnd):
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            SESSION.app_open = False
        except Exception:
            return False
        return True
    return False

def search_whatsapp(contact: str) -> tuple[bool, str]:
    '''Focuses WhatsApp search bar via physical click and keyboard hotkey, then types contact.'''

    hwnd, err = wait_for_whatsapp_ready(timeout=10.0)
    if err or not hwnd:
        return False, err
    try:
        force_foreground(hwnd)
        time.sleep(0.3)
        rect = win32gui.GetWindowRect(hwnd)
        x1, y1, x2, y2 = rect
        S = get_dpi_scale_factor(hwnd)
        pyautogui.press('esc')
        time.sleep(0.15)
        pyautogui.press('esc')
        time.sleep(0.15)
        search_x = x1 + int(140 * S)
        search_y = y1 + int(72 * S)
        pyautogui.moveTo(search_x, search_y, duration=0.2)
        pyautogui.click()
        time.sleep(0.2)
        pyautogui.hotkey('ctrl', 'f')
        time.sleep(0.15)
        pyautogui.hotkey('ctrl', 'a')
        time.sleep(0.1)
        pyautogui.press('backspace')
        time.sleep(0.1)
        safe_paste(contact)
        time.sleep(1.8)
        return (True, '')
    except Exception as e:
        log.error(f'Search failed for {contact}: {e}')
        return False, str(e)

def open_whatsapp_chat(contact: str) -> bool:
    '''Opens WhatsApp chat window for specified contact.'''

    ok, err = search_whatsapp(contact)
    if not ok:
        log.error(f'Failed to focus/search for {contact}: {err}')
        return False
    try:
        pyautogui.press('down')
        time.sleep(0.25)
        pyautogui.press('enter')
        time.sleep(1.5)
        SESSION.active_contact = contact
        return True
    except Exception as e:
        log.error(f'Failed to open chat for {contact}: {e}')
        return False

def resolve_whatsapp_chat(contact_query: str, allow_create: bool=False) -> dict:
    '''Resolves contact query using IdentityResolver if available.'''

    try:
        from core.events.identity_resolver import get_identity_resolver
        resolver = get_identity_resolver()
        res = resolver.resolve_chat(contact_query, allow_create=allow_create)
        if res.status == 'resolved' and res.identity:
            return {'status': 'resolved', 'display_name': res.identity.resolved_chat_name, 'chat_id': res.identity.chat_id}
        if res.status == 'ambiguous':
            return {'status': 'ambiguous', 'candidates': res.candidates, 'message': res.message}
    except Exception as e:
        log.debug(f'Contact resolution info: {e}')
    return {'status': 'not_found', 'display_name': contact_query.strip()}

def send_whatsapp_reply(contact_name: str, message_text: str) -> tuple[bool, str]:
    '''Standard direct sender used by auto-reply and schedulers.'''

    res = run(f'{contact_name}|{message_text}')
    is_err = 'nahi ho paya' in res.lower() or 'error' in res.lower() or 'not found' in res.lower()
    return not is_err, res

def run(query: str='') -> str:
    query = (query or '').strip().strip('"\'')
    agent_name = os.getenv('AGENT_NAME', 'MJ').strip().lower()
    is_nova = agent_name == 'nova'
    honorific = 'Sir' if is_nova else 'Boss'
    if not query:
        hwnd, err = open_whatsapp()
        if err:
            return f'Nahi ho paya {honorific}: {err}'
        return f'Maine WhatsApp Desktop open kar diya hai {honorific}.'
    q_lower = query.lower()
    if q_lower in ('open', 'app|open', 'whatsapp_open', 'launch', 'kholo'):
        hwnd, err = open_whatsapp()
        if err:
            return f'Nahi ho paya {honorific}: {err}'
        return f'Maine WhatsApp Desktop open kar diya hai {honorific}.'
    if q_lower in ('close', 'app|close', 'whatsapp_close', 'band karo'):
        close_whatsapp()
        return f'Maine WhatsApp Desktop close kar diya hai {honorific}.'
    if q_lower in ('minimize', 'app|minimize', 'whatsapp_minimize'):
        minimize_whatsapp()
        return f'Maine WhatsApp Desktop minimize kar diya hai {honorific}.'
    if q_lower in ('rules|list', 'rules', 'active_rules', 'status', 'rules_status'):
        try:
            from core.events.rules_manager import get_rules_manager
        except Exception as e:
            return f'Rules fetch nahi ho paye: {e}'
        return get_rules_manager().get_all_rules_summary()
    if q_lower in ('auto_reply|off', 'stop_auto_reply', 'disable_auto_reply'):
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
            rm.set_global_auto_reply(False)
            rm.disable_all_auto_replies()
            rm.disable_global_custom_response()
        except Exception as e:
            return f'Auto-reply disable nahi ho paya: {e}'
        return f'Done {honorific}. WhatsApp auto-reply aur custom response band kar diye gaye hain.'
    if q_lower in ('auto_reply|on', 'start_auto_reply', 'enable_auto_reply'):
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
        except Exception as e:
            return f'Auto-reply enable nahi ho paya: {e}'
        return rm.set_global_auto_reply(True)
    if q_lower in ('custom_response|off', 'custom_response|stop', 'custom_response|disable'):
        try:
            from core.events.rules_manager import get_rules_manager
        except Exception as e:
            return f'Custom response disable nahi ho paya: {e}'
        return get_rules_manager().disable_global_custom_response()
    parts = [p.strip() for p in query.split('|')]
    first = parts[0]
    first_lower = first.lower()
    if first_lower in ('custom_response', 'custom_reply', 'global_custom_response', 'custom') and len(parts) > 1:
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
            subparts = parts[1].split('|', 1)
            cmd = subparts[0].strip().lower()
            if cmd in ('off', 'stop', 'disable'):
                return rm.disable_global_custom_response()
            if cmd == 'exact' and len(subparts) > 1:
                return rm.set_global_custom_response(exact_message=subparts[1].strip(), enabled=True)
            if cmd == 'set' and len(subparts) > 1:
                return rm.set_global_custom_response(instruction=subparts[1].strip(), enabled=True)
        except Exception as e:
            return f'Custom response set nahi ho paya: {e}'
        return rm.set_global_custom_response(instruction=parts[1], enabled=True)
    if first_lower == 'monitor' and len(parts) > 1:
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
            if parts[1].lower() in ('on', 'enable', 'start', 'true'):
                return rm.set_monitoring_enabled(True)
        except Exception as e:
            return f'Monitoring setting error: {e}'
        return rm.set_monitoring_enabled(False)
    if first_lower == 'app' and len(parts) > 1:
        sub_act = parts[1].lower()
        if sub_act in ('open', 'start', 'launch'):
            hwnd, err = open_whatsapp()
            if err:
                return f'Nahi ho paya {honorific}: {err}'
            return f'Maine WhatsApp Desktop open kar diya hai {honorific}.'
        if sub_act in ('close', 'exit', 'quit'):
            close_whatsapp()
            return f'Maine WhatsApp Desktop close kar diya hai {honorific}.'
        if sub_act in ('minimize', 'hide'):
            minimize_whatsapp()
            return f'Maine WhatsApp Desktop minimize kar diya hai {honorific}.'
    if first_lower in ('rule', 'rules') and len(parts) > 1:
        subparts = parts[1].split('|')
        cmd_or_target = subparts[0].strip()
        if not subparts or cmd_or_target.lower() in ('list', 'show', 'active', 'status'):
            try:
                from core.events.rules_manager import get_rules_manager
            except Exception as e:
                return f'Rules error: {e}'
            return get_rules_manager().get_all_rules_summary()
        if cmd_or_target.lower() == 'global':
            submode = subparts[1].strip().lower() if len(subparts) > 1 else 'auto_reply'
            try:
                from core.events.rules_manager import get_rules_manager
                rm = get_rules_manager()
                if submode in ('stop', 'disable', 'off'):
                    rm.set_global_auto_reply(False)
                    return rm.disable_all_auto_replies()
            except Exception as e:
                return f'Global rule error: {e}'
            return rm.set_global_auto_reply(True)
        target_contact = cmd_or_target
        target_mode = subparts[1].strip().lower() if len(subparts) > 1 else 'auto_reply'
        extra_param = subparts[2].strip() if len(subparts) > 2 else ''
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
            if target_mode in ('stop', 'disable', 'off'):
                return rm.disable_chat_auto_reply(target_contact)
        except Exception as e:
            return f'Rule error: {e}'
        return rm.set_chat_rule(target_contact, mode=target_mode, instruction=extra_param, enabled=True)
    if first_lower in ('auto_reply', 'auto_reply_rule') and len(parts) > 1:
        subparts = parts[1].split('|')
        target_contact = subparts[0].strip()
        if target_contact.lower() in ('off', 'stop', 'disable'):
            try:
                from core.events.rules_manager import get_rules_manager
                rm = get_rules_manager()
                rm.set_global_auto_reply(False)
                rm.disable_all_auto_replies()
            except Exception as e:
                return f'Auto-reply error: {e}'
            return rm.disable_global_custom_response()
        if target_contact.lower() in ('on', 'start', 'enable'):
            try:
                from core.events.rules_manager import get_rules_manager
                rm = get_rules_manager()
            except Exception as e:
                return f'Auto-reply error: {e}'
            return rm.set_global_auto_reply(True)
        target_state = subparts[1].strip().lower() if len(subparts) > 1 else 'on'
        instr = subparts[2].strip() if len(subparts) > 2 else ''
        try:
            from core.events.rules_manager import get_rules_manager
            rm = get_rules_manager()
            if target_state in ('off', 'stop', 'disable'):
                return rm.disable_chat_auto_reply(target_contact)
        except Exception as e:
            return f'Auto-reply rule error: {e}'
        return rm.set_chat_rule(target_contact, mode='auto_reply', instruction=instr, enabled=True)
    if first_lower == 'current' and len(parts) > 1:
        sub_cmd = parts[1].lower()
        if sub_cmd == 'resend':
            if SESSION.last_sent_message:
                safe_paste(SESSION.last_sent_message)
                time.sleep(0.2)
                pyautogui.press('enter')
                return f"Maine pichla message resend kar diya hai {honorific}: '{SESSION.last_sent_message}'."
            return f'{honorific}, koi pichla message record nahi mila resend karne ke liye.'
        if sub_cmd == 'clear':
            pyautogui.hotkey('ctrl', 'a')
            time.sleep(0.15)
            pyautogui.press('backspace')
            return f'Maine WhatsApp input box clear kar diya hai {honorific}.'
    contact = ''
    action_type = 'send'
    payload = ''
    if first_lower in ('send', 'msg', 'message') and len(parts) >= 3:
        contact = parts[1]
        action_type = 'send'
        payload = '|'.join(parts[2:])
    elif first_lower in ('send', 'msg', 'message') and len(parts) == 2:
        contact = parts[1]
        action_type = 'open'
    elif first_lower in ('search', 'find', 'search_contact', 'search_chat') and len(parts) >= 2:
        contact = parts[1]
        action_type = 'search'
    elif first_lower in ('call', 'voice', 'voice_call') and len(parts) >= 2:
        contact = parts[1]
        action_type = 'voice'
    elif first_lower in ('video', 'video_call') and len(parts) >= 2:
        contact = parts[1]
        action_type = 'video'
    elif first_lower in ('open', 'open_chat') and len(parts) >= 2:
        contact = parts[1]
        action_type = 'open'
    elif first_lower in ('type', 'draft') and len(parts) >= 3:
        contact = parts[1]
        action_type = 'type'
        payload = '|'.join(parts[2:])
    else:
        if first_lower in ('schedule', 'schedule_message') and len(parts) >= 4:
            contact = parts[1]
            time_expr = parts[2]
            msg = '|'.join(parts[3:])
            try:
                from core.events.message_scheduler import get_message_scheduler
                ok, detail, task = get_message_scheduler().schedule_message(contact, time_expr, msg)
                if ok and task:
                    return f"Theek hai {honorific}, WhatsApp message schedule kar diya gaya hai for {contact} at {task.scheduled_time_str}: '{msg}'"
            except Exception as e:
                return f'Schedule error: {e}'
            return f'Nahi ho paya {honorific}: {detail}'
        if '|' not in query:
            if first_lower.startswith('search ') or first_lower.startswith('find '):
                contact = query.split(maxsplit=1)[1].strip()
                action_type = 'search'
            else:
                contact = query.strip()
                action_type = 'search'
        elif len(parts) >= 2:
            contact = parts[0]
            second_part = '|'.join(parts[1:]).strip()
            second_lower = second_part.lower()
            if second_lower in ('voice', 'call', 'voice_call'):
                action_type = 'voice'
            elif second_lower in ('video', 'video_call'):
                action_type = 'video'
            elif second_lower in ('open', 'open_chat'):
                action_type = 'open'
            elif second_lower in ('search', 'find', 'search_only'):
                action_type = 'search'
            elif second_lower == 'send_typed':
                action_type = 'send_typed'
            elif second_part.startswith('type:'):
                action_type = 'type'
                payload = second_part[5:]
            else:
                action_type = 'send'
                payload = second_part
    if not contact:
        return f'{honorific}, WhatsApp contact name specify kijiye.'
    if action_type in ('send', 'type') and payload and contains_profanity(payload):
        log.warning(f"WhatsApp message blocked due to profanity: '{payload}'")
        refuse_verb = 'kar sakta' if is_nova else 'kar sakti'
        return f'{honorific}, is message mein objectionable words/gaaliyaan hain. Main ye send/type nahi {refuse_verb}!'
    res_info = resolve_whatsapp_chat(contact, allow_create=False)
    if res_info.get('status') == 'ambiguous':
        return res_info.get('message', 'Contact name is ambiguous.')
    if res_info.get('status') == 'resolved' and res_info.get('display_name'):
        contact = res_info.get('display_name')
    if action_type == 'search':
        ok, err = search_whatsapp(contact)
        if not ok:
            return f'Nahi ho paya {honorific}: {err}'
        pyautogui.press('down')
        time.sleep(0.2)
        log.info(f'Successfully searched for {contact} in WhatsApp.')
        return f"Maine WhatsApp par '{contact}' search kar diya hai {honorific}. Results screen par dekh sakte hain."
    if not open_whatsapp_chat(contact):
        return f'Nahi ho paya {honorific}: {contact} ki chat open nahi ho saki.'
    if action_type == 'open':
        log.info(f'Opened WhatsApp chat thread for {contact}.')
        return f'Maine WhatsApp par {contact} ki chat window open kar di hai {honorific}.'
    hwnd = SESSION.hwnd or find_whatsapp_hwnd()
    try:
        if action_type in ('voice', 'video'):
            rect = win32gui.GetWindowRect(hwnd)
            x1, y1, x2, y2 = rect
            S = get_dpi_scale_factor(hwnd)
            y_coord = y1 + int(77 * S)
            if action_type == 'voice':
                x_coord = x2 - int(153 * S)
                action_text = 'voice call'
            else:
                x_coord = x2 - int(198 * S)
                action_text = 'video call'
            log.info(f'Clicking call button at: ({x_coord}, {y_coord})')
            pyautogui.moveTo(x_coord, y_coord, duration=0.4)
            pyautogui.click()
            verb = 'laga diya hai' if is_nova else 'lga di hai'
            return f'Maine {contact} ko WhatsApp par {action_text} {verb} {honorific}.'
        rect = win32gui.GetWindowRect(hwnd)
        x1, y1, x2, y2 = rect
        S = get_dpi_scale_factor(hwnd)
        x_click = x1 + int((x2 - x1) * 0.65)
        y_click = y2 - int(45 * S)
        pyautogui.moveTo(x_click, y_click, duration=0.25)
        pyautogui.click()
        time.sleep(0.3)
        if action_type == 'type':
            safe_paste(payload)
            future_verb = 'karunga' if is_nova else 'karungi'
            return f'Maine {contact} ke chat input field me message type kar diya hai {honorific}. Jab aap kahenge tab send {future_verb}.'
        if action_type == 'send_typed':
            pyautogui.press('enter')
            time.sleep(0.3)
            return f'Maine {contact} ko typed message send kar diya hai {honorific}.'
        safe_paste(payload)
        time.sleep(0.2)
        pyautogui.press('enter')
        time.sleep(0.3)
        SESSION.active_contact = contact
        SESSION.last_sent_message = payload
        log.info(f'Successfully sent WhatsApp message to {contact}')
    except Exception as e:
        log.error(f'WhatsApp automation failed: {e}', exc_info=True)
        return f'WhatsApp operation me error aayi {honorific}: {e}'
    return f'Maine {contact} ko WhatsApp par message send kar diya hai {honorific}.'

