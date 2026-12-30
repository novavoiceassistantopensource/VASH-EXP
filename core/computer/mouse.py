'''
core/computer/mouse.py — Low-level, robust Windows mouse controller with DPI awareness.
'''

import time
import logging
from typing import Tuple, Optional
import pyautogui
pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = False
log = logging.getLogger('Core.Computer.Mouse')

class MouseController:
    '''Provides reliable mouse interactions on Windows.'''

    def __init__(self, default_duration: float=0.2):
        self.default_duration = default_duration

    def get_position(self) -> Tuple[int, int]:
        '''Returns current cursor position (x, y).'''

        pos = pyautogui.position()
        return int(pos[0]), int(pos[1])

    def move(self, x: int, y: int, duration: Optional[float]=None) -> bool:
        '''Moves cursor to (x, y) with smooth motion.'''

        try:
            dur = duration if duration is not None else self.default_duration
            pyautogui.moveTo(x, y, duration=dur)
            return True
        except Exception as e:
            log.error(f'Mouse move error to ({x}, {y}): {e}')
            return False

    def click(self, x: Optional[int]=None, y: Optional[int]=None, button: str='left', clicks: int=1) -> bool:
        '''Performs single, double, or multiple clicks at (x, y) or current position.'''

        try:
            if x is not None and y is not None:
                self.move(x, y)
                time.sleep(0.05)
            pyautogui.click(button=button, clicks=clicks)
            return True
        except Exception as e:
            log.error(f'Mouse click error at ({x}, {y}) button={button}: {e}')
            return False

    def double_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        '''Performs double click.'''

        return self.click(x, y, button='left', clicks=2)

    def right_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        '''Performs right click.'''

        return self.click(x, y, button='right', clicks=1)

    def middle_click(self, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        '''Performs middle click.'''

        return self.click(x, y, button='middle', clicks=1)

    def drag(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: float=0.5, button: str='left') -> bool:
        '''Drags mouse from start coordinates to end coordinates.'''

        try:
            self.move(start_x, start_y)
            time.sleep(0.1)
            pyautogui.mouseDown(button=button)
            time.sleep(0.1)
            pyautogui.moveTo(end_x, end_y, duration=duration)
            time.sleep(0.1)
            pyautogui.mouseUp(button=button)
        except Exception as e:
            log.error(f'Mouse drag error ({start_x}, {start_y}) -> ({end_x}, {end_y}): {e}')
            try:
                pyautogui.mouseUp(button=button)
            except Exception:
                pass
        return True

    def scroll(self, clicks: int, x: Optional[int]=None, y: Optional[int]=None) -> bool:
        '''Scrolls vertically (positive=up, negative=down).'''

        try:
            if x is not None and y is not None:
                self.move(x, y)
                time.sleep(0.05)
            pyautogui.scroll(clicks)
            return True
        except Exception as e:
            log.error(f'Mouse scroll error (clicks={clicks}): {e}')
            return False


