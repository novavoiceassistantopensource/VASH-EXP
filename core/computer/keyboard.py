'''
core/computer/keyboard.py — Low-level, robust Windows keyboard controller with clipboard pasting and hotkeys.
'''

import time
import logging
from typing import List, Union
import pyautogui
import pyperclip
pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = False
log = logging.getLogger('Core.Computer.Keyboard')
KEY_ALIASES = {'control': 'ctrl', 'ctl': 'ctrl', 'escape': 'esc', 'return': 'enter', 'windows': 'win', 'command': 'win', 'super': 'win', 'option': 'alt', 'delete': 'delete', 'del': 'delete', 'spacebar': 'space', 'back': 'backspace', 'pgup': 'pageup', 'pgdn': 'pagedown', 'down_arrow': 'down', 'up_arrow': 'up', 'left_arrow': 'left', 'right_arrow': 'right'}

class KeyboardController:
    '''Provides keyboard automation on Windows.'''

    @staticmethod
    def normalize_key(k: str) -> str:
        k_clean = k.strip().lower()
        return KEY_ALIASES.get(k_clean, k_clean)

    def type_text(self, text: str, use_clipboard: bool=True, interval: float=0.02) -> bool:
        '''
        Types string. If use_clipboard is True, pastes via clipboard for instant speed
        and flawless Unicode/Hindi/emoji support.
        '''

        try:
            if not text:
                return True
            if use_clipboard:
                old_clipboard = pyperclip.paste()
                try:
                    pyperclip.copy(text)
                    time.sleep(0.05)
                    pyautogui.hotkey('ctrl', 'v')
                    time.sleep(0.05)
                finally:
                    time.sleep(0.1)
                    pyperclip.copy(old_clipboard)
            try:
                time.sleep(0.1)
                pyperclip.copy(old_clipboard)
            except Exception:
                return True
            else:
                return True
        except Exception as e:
            log.error(f"Failed to type text '{text[:20]}...': {e}")
            return False
        return True

    def press_key(self, key: str, repeat: int=1, interval: float=0.05) -> bool:
        '''Presses and releases a single key, repeated N times.'''

        try:
            norm_key = self.normalize_key(key)
            for _ in range(repeat):
                pyautogui.press(norm_key)
                if interval > 0:
                    time.sleep(interval)
            return True
        except Exception as e:
            log.error(f"Failed to press key '{key}': {e}")
            return False

    def hotkey(self, *keys: str) -> bool:
        """Presses a hotkey combination (e.g., 'ctrl', 'c' or 'alt', 'f4')."""

        try:
            all_keys = []
            for k in keys:
                if '+' in k:
                    all_keys.extend([self.normalize_key(sub) for sub in k.split('+')])
                else:
                    all_keys.append(self.normalize_key(k))
        except Exception as e:
            log.error(f'Failed to trigger hotkey {keys}: {e}')
            return False
        pyautogui.hotkey(*all_keys)
        time.sleep(0.05)
        return True

    def key_down(self, key: str) -> bool:
        '''Holds a key down.'''

        try:
            pyautogui.keyDown(self.normalize_key(key))
            return True
        except Exception as e:
            log.error(f"Failed to hold key down '{key}': {e}")
            return False

    def key_up(self, key: str) -> bool:
        '''Releases a held key.'''

        try:
            pyautogui.keyUp(self.normalize_key(key))
            return True
        except Exception as e:
            log.error(f"Failed to release key '{key}': {e}")
            return False


