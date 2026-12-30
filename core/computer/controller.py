'''
core/computer/controller.py — Unified Master Computer Controller aggregating Mouse, Keyboard, Screen, Windows, and Apps.
'''

import logging
from typing import (Dict, List, Optional, Tuple, Any)
from PIL import Image
from core.computer.mouse import MouseController
from core.computer.keyboard import KeyboardController
from core.computer.screen import ScreenController
from core.computer.windows import WindowController
from core.computer.apps import AppController
log = logging.getLogger('Core.Computer.Controller')

class ComputerController:
    '''
    Unified entry point for all physical & programmatic control of the Windows laptop.
    '''

    def __init__(self):
        self.mouse = MouseController()
        self.keyboard = KeyboardController()
        self.screen = ScreenController()
        self.windows = WindowController()
        self.apps = AppController()

    def move_mouse(self, x: int, y: int, duration: Optional[float]=None) -> bool:
        return self.mouse.move(x, y, duration)

    def click(self, x: Optional[int]=None, y: Optional[int]=None, button: str='left', clicks: int=1) -> bool:
        return self.mouse.click(x, y, button=button, clicks=clicks)

    def double_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        return self.mouse.double_click(x, y)

    def right_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        return self.mouse.right_click(x, y)

    def middle_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        return self.mouse.middle_click(x, y)

    def drag(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: float=0.5) -> bool:
        return self.mouse.drag(start_x, start_y, end_x, end_y, duration=duration)

    def scroll(self, clicks: int, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        return self.mouse.scroll(clicks, x, y)

    def get_cursor_position(self) -> Tuple[int, int]:
        return self.mouse.get_position()

    def type_text(self, text: str, use_clipboard: bool=True) -> bool:
        return self.keyboard.type_text(text, use_clipboard=use_clipboard)

    def press_key(self, key: str, repeat: int=1) -> bool:
        return self.keyboard.press_key(key, repeat=repeat)

    def hotkey(self, *keys: str) -> bool:
        return self.keyboard.hotkey(*keys)

    def screenshot(self, monitor_idx: int=1, save_path: Optional[str]=None) -> Image.Image:
        return self.screen.screenshot(monitor_idx=monitor_idx, save_path=save_path)

    def screenshot_region(self, left: int, top: int, width: int, height: int, save_path: Optional[str]=None) -> Image.Image:
        return self.screen.screenshot_region(left, top, width, height, save_path=save_path)

    def get_screen_dimensions(self) -> Tuple[int, int]:
        return self.screen.get_screen_dimensions()

    def get_monitors(self) -> List[Dict[str, Any]]:
        return self.screen.get_monitors()

    def get_active_window(self) -> Optional[Dict[str, Any]]:
        return self.windows.get_active_window()

    def list_windows(self) -> List[Dict[str, Any]]:
        return self.windows.list_windows()

    def focus_window(self, target: Any) -> bool:
        return self.windows.focus_window(target)

    def minimize_window(self, target: Any) -> bool:
        return self.windows.minimize_window(target)

    def maximize_window(self, target: Any) -> bool:
        return self.windows.maximize_window(target)

    def restore_window(self, target: Any) -> bool:
        return self.windows.restore_window(target)

    def move_resize_window(self, target: Any, x: int, y: int, width: int, height: int) -> bool:
        return self.windows.move_resize_window(target, x, y, width, height)

    def close_window(self, target: Any) -> bool:
        return self.windows.close_window(target)

    def detect_installed_apps(self) -> List[str]:
        return self.apps.detect_installed_applications()

    def detect_running_app(self, app_name: str) -> Optional[int]:
        return self.apps.detect_running_application(app_name)

    def launch_app(self, app_name: str, args: Optional[List[str]]=None) -> bool:
        return self.apps.launch_application(app_name, args=args)

    def wait_for_app_startup(self, app_name: str, timeout: float=6.0) -> bool:
        return self.apps.wait_for_application_startup(app_name, timeout=timeout)

    def terminate_app(self, app_name: str, force: bool=False) -> bool:
        return self.apps.terminate_application(app_name, force=force)


_global_controller: Optional[ComputerController] = None

def get_computer_controller() -> ComputerController:
    global _global_controller
    if _global_controller is None:
        _global_controller = ComputerController()
    return _global_controller

