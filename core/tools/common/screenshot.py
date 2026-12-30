'''

Tools/screenshot.py - Take Screen Capture

'''

import os
import time
import pyautogui
TOOL_NAME = 'take_screenshot'
IS_SILENT = True
TRIGGER_HINT = 'screenshot lo, capture screen, screen photo'

def run() -> str:
    try:
        os.makedirs('screenshots', exist_ok=True)
        filename = f'screenshots/screenshot_{int(time.time())}.png'
        pyautogui.screenshot(filename)
        abs_path = os.path.abspath(filename)
        file_url = 'file:///' + abs_path.replace('\\', '/')
        return f'[IMAGE:{file_url}] Screenshot captured successfully Boss!'
    except Exception as e:
        return f'Screenshot error: {e}'

