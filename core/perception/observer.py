'''
core/perception/observer.py — Perception coordinator and snapshot caching engine.
'''

import time
import logging
from typing import (Optional, Dict, Any)
from core.computer.controller import ComputerController, get_computer_controller
from core.perception.state import ComputerState, UIElement
from core.perception.ui_tree import UITreeInspector
from core.perception.vision import VisionGrounder
log = logging.getLogger('Core.Perception.Observer')

class ComputerObserver:
    '''Coordinates computer state observation, UIA inspection, and visual grounding.'''

    def __init__(self, controller: Optional[ComputerController]=None):
        self.controller = controller or get_computer_controller()
        self.ui_inspector = UITreeInspector()
        self.vision_grounder = VisionGrounder()
        self._cached_state = None
        self._cached_at = 0.0
        self.cache_ttl = 1.2

    def invalidate_cache(self):
        '''Invalidates cached observation after an action has executed.'''

        self._cached_state = None
        self._cached_at = 0.0

    def observe(self, force_fresh: bool=False, include_ui_elements: bool=True, take_screenshot: bool=False) -> ComputerState:
        '''
        Gathers current computer state. If called within cache_ttl and force_fresh=False,
        returns cached snapshot.
        '''

        now = time.time()
        if not force_fresh:
            if self._cached_state and now - self._cached_at < self.cache_ttl:
                return self._cached_state
        active_win = self.controller.get_active_window()
        act_app = active_win.get('process_name', 'Unknown') if active_win else 'Desktop'
        w, h = self.controller.get_screen_dimensions()
        monitors = self.controller.get_monitors()
        screen_data = {'width': w, 'height': h, 'monitors': monitors}
        cx, cy = self.controller.get_cursor_position()
        cursor_data = {'x': cx, 'y': cy}
        windows = self.controller.list_windows()
        elements = []
        if include_ui_elements and active_win and active_win.get('hwnd'):
            elements = self.ui_inspector.crawl_window(active_win['hwnd'])
        shot_path = None
        if take_screenshot:
            shot_path = f'screenshots/obs_{int(now * 1000)}.png'
            self.controller.screenshot(save_path=shot_path)
        state = ComputerState(timestamp=now, active_window=active_win, active_application=act_app, windows=windows, screen=screen_data, cursor=cursor_data, ui_elements=elements, screenshot_path=shot_path)
        self._cached_state = state
        self._cached_at = now
        return state

    def locate_target(self, target_name: str) -> Optional[Dict[str, Any]]:
        '''
        Multi-layer locator:
        1. Try UI Automation tree matching.
        2. Fallback to screenshot-based Vision Grounding.
        '''

        active_win = self.controller.get_active_window()
        hwnd = active_win.get('hwnd') if active_win else None
        el = self.ui_inspector.find_element(target_name, hwnd=hwnd)
        if el:
            return {'source': 'ui_automation', 'element': el, 'x': el.center[0], 'y': el.center[1], 'confidence': 1.0, 'bounds': el.bounds}
        log.info(f"Target '{target_name}' not in UIA tree. Trying Vision Grounder...")
        img = self.controller.screenshot()
        vis_res = self.vision_grounder.locate_target_visually(img, target_name)
        if vis_res and vis_res.get('found'):
            return {'source': 'vision', 'x': vis_res['x'], 'y': vis_res['y'], 'confidence': vis_res.get('confidence', 0.8), 'bounds': vis_res.get('box', [0, 0, 0, 0]), 'description': vis_res.get('description', '')}


_global_observer: Optional[ComputerObserver] = None

def get_computer_observer() -> ComputerObserver:
    global _global_observer
    if _global_observer is None:
        _global_observer = ComputerObserver()
    return _global_observer

