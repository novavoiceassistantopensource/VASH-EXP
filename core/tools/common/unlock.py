'''
Tools/unlock.py — Low-Level Hardware Scancode Windows PC Unlock Tool for MJ/Nova
'''

import ctypes
import time
import json
import os
import logging
import pyautogui
pyautogui.FAILSAFE = False
log = logging.getLogger('MJ.unlock')
TOOL_NAME = 'unlock_pc'
TOOL_PREFIX = 'unlock:'
IS_SILENT = False
TRIGGER_HINT = 'unlock karo, PC unlock, screen unlock karo, PIN save karo'
CREDENTIALS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lock_credentials.json')
INPUT_KEYBOARD = 1
KEYEVENTF_SCANCODE = 8
KEYEVENTF_KEYUP = 2

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', ctypes.c_ushort), ('wScan', ctypes.c_ushort), ('dwFlags', ctypes.c_ulong), ('time', ctypes.c_ulong), ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))]

class INPUT(ctypes.Structure):
    class _INPUT(ctypes.Union):
        _fields_ = [('ki', KEYBDINPUT)]

    _anonymous_ = ('_input',)
    _fields_ = [('type', ctypes.c_ulong), ('_input', _INPUT)]

SCANCODE_MAP = {'1': 2, '2': 3, '3': 4, '4': 5, '5': 6, '6': 7, '7': 8, '8': 9, '9': 10, '0': 11, 'a': 30, 'b': 48, 'c': 46, 'd': 32, 'e': 18, 'f': 33, 'g': 34, 'h': 35, 'i': 23, 'j': 36, 'k': 37, 'l': 38, 'm': 50, 'n': 49, 'o': 24, 'p': 25, 'q': 16, 'r': 19, 's': 31, 't': 20, 'u': 22, 'v': 47, 'w': 17, 'x': 45, 'y': 21, 'z': 44, 'space': 57, 'enter': 28}

def send_scancode(scancode: int):
    extra = ctypes.c_ulong(0)
    ii_down = INPUT()
    ii_down.type = INPUT_KEYBOARD
    ii_down.ki = KEYBDINPUT(0, scancode, KEYEVENTF_SCANCODE, 0, ctypes.pointer(extra))
    ctypes.windll.user32.SendInput(1, ctypes.pointer(ii_down), ctypes.sizeof(ii_down))
    time.sleep(0.04)
    ii_up = INPUT()
    ii_up.type = INPUT_KEYBOARD
    ii_up.ki = KEYBDINPUT(0, scancode, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, ctypes.pointer(extra))
    ctypes.windll.user32.SendInput(1, ctypes.pointer(ii_up), ctypes.sizeof(ii_up))

def type_hardware_pin(pin_str: str):
    log.info(f'Injecting hardware scancodes for PIN length: {len(pin_str)}...')
    for c in str(pin_str).lower():
        if c in SCANCODE_MAP:
            send_scancode(SCANCODE_MAP[c])
            time.sleep(0.05)

def save_pin(pin: str) -> str:
    try:
        clean_pin = pin.strip()
        data = {'pin': clean_pin}
        with open(CREDENTIALS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        log.info(f'Saved Windows lock PIN ({clean_pin}) to local configuration.')
    except Exception as e:
        return f'Failed to save PIN: {e}'
    return f'Windows PIN ({clean_pin}) save ho gaya hai Boss.'

def load_pin() -> str:
    try:
        if os.path.exists(CREDENTIALS_FILE):
            with open(CREDENTIALS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                val = data.get('pin', '').strip()
                if val:
                    return val
            return '1245'
    except Exception:
        pass
    return '1245'

def clear_pin() -> str:
    try:
        if os.path.exists(CREDENTIALS_FILE):
            os.remove(CREDENTIALS_FILE)
        return 'Saved PIN remove ho gaya hai Boss.'
    except Exception as e:
        return f'Failed to remove PIN: {e}'

def unlock_workstation(custom_pin: str=None) -> str:
    try:
        pin_to_use = custom_pin if custom_pin else load_pin()
        log.info(f'Initiating Hardware Scancode Unlock Sequence for PIN: {pin_to_use}...')
        ctypes.windll.user32.mouse_event(1, 10, 10, 0, 0)
        time.sleep(0.15)
        send_scancode(SCANCODE_MAP['space'])
        time.sleep(0.5)
        try:
            sw, sh = pyautogui.size()
            pyautogui.click(sw // 2, sh // 2)
        except Exception:
            ctypes.windll.user32.mouse_event(6, 0, 0, 0, 0)
        else:
            time.sleep(0.5)
            if pin_to_use:
                type_hardware_pin(str(pin_to_use))
                time.sleep(0.25)
                send_scancode(SCANCODE_MAP['enter'])
                log.info('Hardware Scancode PIN injection complete.')
                return 'PC unlock kar diya hai Boss'
            send_scancode(SCANCODE_MAP['enter'])
    except Exception as e:
        log.error(f'Hardware scancode unlock error: {e}', exc_info=True)
        return f'Unlock error: {e}'
    return 'Boss, PIN save nahi mila. Hardware unlock signal bhej diya hai.'

def run(query: str='') -> str:
    q = query.strip().lower()
    if 'set_pin' in q or 'save_pin' in q or 'pin save' in q or 'save pin' in q:
        parts = query.split('|')
        if len(parts) > 1 and parts[1].strip():
            return save_pin(parts[1].strip())
        words = query.split()
        for w in reversed(words):
            if w.isdigit() or w.isalnum():
                return save_pin(w)
        return "Please specify your PIN, e.g. 'MJ, mera PIN 1245 save karo'"
    if 'clear_pin' in q or 'remove_pin' in q:
        return clear_pin()
    parts = query.split('|')
    custom_pin = parts[1].strip() if len(parts) > 1 else None
    return unlock_workstation(custom_pin)

