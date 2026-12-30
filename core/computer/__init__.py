import sys
import ctypes

def _enable_windows_dpi_awareness():
    '''Ensures process is DPI-aware so coordinates match physical screen pixels regardless of Windows display scaling.'''

    if sys.platform == 'win32':
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
                return
            except Exception:
                pass

_enable_windows_dpi_awareness()
from core.computer.mouse import MouseController
from core.computer.keyboard import KeyboardController
from core.computer.screen import ScreenController
from core.computer.windows import WindowController
from core.computer.apps import AppController
from core.computer.controller import ComputerController, get_computer_controller
__all__ = ['MouseController', 'KeyboardController', 'ScreenController', 'WindowController', 'AppController', 'ComputerController', 'get_computer_controller']
