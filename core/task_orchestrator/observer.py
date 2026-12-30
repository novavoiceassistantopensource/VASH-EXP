'''
core/task_orchestrator/observer.py — Screen Observation and State Understanding Engine.
Captures active applications, window titles, UI accessibility trees, and visual targets.
Normalizes screen coordinates against physical display dimensions and validates target bounds.
Strictly adheres to Section 2 of NOVA Human-Like Visual Computer Control specification.
'''

import os
import time
import logging
from typing import (Dict, List, Optional, Any, Tuple)
from core.task_orchestrator.models import ScreenObservation, VisibleTarget
log = logging.getLogger('Core.TaskOrchestrator.Observer')

class VisualTaskObserver:
    '''
    Observes desktop state, detects active applications/windows,
    maps interactable UI elements, and extracts visual target coordinates.
    '''

    def __init__(self, computer_controller: Optional[Any]=None, computer_observer: Optional[Any]=None):
        self._controller = computer_controller
        self._observer = computer_observer
        self._last_observation = None
        self._mock_observation_provider = None

    def set_mock_provider(self, provider: Any):
        '''Allows injecting deterministic mock observations for automated testing.'''

        self._mock_observation_provider = provider

    def _get_controller(self):
        if self._controller is None:
            try:
                from core.computer.controller import get_computer_controller
                self._controller = get_computer_controller()
            except Exception as e:
                log.debug(f'Could not load computer controller: {e}')
            return self._controller
        return self._controller

    def _get_observer(self):
        if self._observer is None:
            try:
                from core.perception.observer import ComputerObserver
                self._observer = ComputerObserver(controller=self._get_controller())
            except Exception as e:
                log.debug(f'Could not load computer observer: {e}')
            return self._observer
        return self._observer

    def get_screen_dimensions(self) -> Tuple[int, int]:
        '''Returns primary display resolution (width, height).'''

        ctrl = self._get_controller()
        if ctrl and hasattr(ctrl, 'get_screen_dimensions'):
            try:
                return ctrl.get_screen_dimensions()
            except Exception:
                return (1920, 1080)

    def validate_coordinates(self, x: int, y: int) -> bool:
        '''
        Validates that coordinates lie within the physical boundaries of the screen.
        Prevents executing off-screen or negative coordinate clicks.
        '''

        w, h = self.get_screen_dimensions()
        if 0 <= x <= w:
            return 0 <= y <= h

    @staticmethod
    def extract_ui_location(title: str, app_name: str) -> str:
        '''
        Generic state extraction: returns the active window title, document name,
        browser tab, or page header without application-specific assumptions.
        '''

        if not title:
            return 'Desktop'
        return title.strip() or 'Desktop'

    extract_folder_location = extract_ui_location
    @staticmethod
    def detect_dialogs(window_title: str, ui_elements: List[Any]) -> List[str]:
        '''Detects modal dialogs, confirm prompts, save-as, or error alerts.'''

        dialogs = []
        t_low = window_title.lower()
        if any((term in t_low for term in ('confirm', 'dialog', 'warning', 'error', 'save as', 'open file', 'replace'))):
            dialogs.append(window_title)
        for el in ui_elements:
            el_name = getattr(el, 'name', '') or ''
            el_type = getattr(el, 'control_type', '') or ''
            if el_type.lower() not in ('dialog', 'window'):
                continue
            if el_name:
                dialogs.append(el_name)
        return list(set(dialogs))

    def capture_observation(self, take_screenshot: bool=False, force_fresh: bool=True) -> ScreenObservation:
        '''
        Gathers current computer state adhering strictly to Section 2:
        - active_application
        - current_location / active_window
        - visible_targets (label, type, position {x, y}, confidence, bounds)
        - dialogs
        - screen_dimensions
        - cursor_position
        '''

        if self._mock_observation_provider:
            obs = self._mock_observation_provider()
            if isinstance(obs, ScreenObservation):
                self._last_observation = obs
                return obs
        w, h = self.get_screen_dimensions()
        ctrl = self._get_controller()
        obs_eng = self._get_observer()
        active_win = None
        act_app = 'Desktop'
        win_title = 'Desktop'
        cursor_pos = {'x': 0, 'y': 0}
        if ctrl:
            try:
                active_win = ctrl.get_active_window()
                if active_win:
                    win_title = active_win.get('title', 'Desktop') or 'Desktop'
                    act_app = active_win.get('process_name', '') or active_win.get('class_name', 'Desktop')
                cx, cy = ctrl.get_cursor_position()
                cursor_pos = {'x': cx, 'y': cy}
            except Exception as e:
                log.debug(f'Failed to fetch active window or cursor: {e}')
        location = self.extract_folder_location(win_title, act_app)
        visible_targets = []
        raw_elements = []
        focused_text = None
        if obs_eng:
            try:
                comp_state = obs_eng.observe(force_fresh=force_fresh, include_ui_elements=True, take_screenshot=take_screenshot)
                raw_elements = comp_state.ui_elements or []
                for el in raw_elements:
                    c_type = getattr(el, 'control_type', '').lower()
                    val = getattr(el, 'value', None)
                    if not val:
                        continue
                    if focused_text:
                        continue
                    if c_type in ('document', 'edit', 'text') or len(str(val).strip()) > 3:
                        focused_text = str(val).strip()[:1000]
                for el in raw_elements[:35]:
                    name = getattr(el, 'name', '')
                    val = getattr(el, 'value', None)
                    c_type = getattr(el, 'control_type', 'element')
                    center = getattr(el, 'center', [0, 0])
                    bounds = getattr(el, 'bounds', None)
                    display_label = name or (str(val)[:30] if val else '')
                    if not display_label:
                        continue
                    if not center:
                        continue
                    if len(center) == 2:
                        cx, cy = center[0], center[1]
                        if not self.validate_coordinates(cx, cy):
                            continue
                        target = VisibleTarget(label=display_label, type=c_type.lower() if c_type else 'element', position={'x': cx, 'y': cy}, confidence=0.95, bounds=bounds, value=str(val)[:300] if val else None)
                        visible_targets.append(target)
            except Exception as e:
                log.debug(f'UI element observation error: {e}')
        dialogs = self.detect_dialogs(win_title, raw_elements)
        open_windows = []
        if ctrl and hasattr(ctrl, 'list_windows'):
            try:
                raw_wins = ctrl.list_windows() or []
                fg_hwnd = active_win.get('hwnd') if active_win else None
                for rw in raw_wins:
                    if not isinstance(rw, dict):
                        continue
                    w_title = (rw.get('title') or '').strip()
                    w_proc = rw.get('process_name') or rw.get('app_name') or 'unknown'
                    if not w_title:
                        continue
                    is_fg = bool(rw.get('is_foreground')) or fg_hwnd and rw.get('hwnd') == fg_hwnd
                    open_windows.append({'title': w_title, 'process_name': w_proc, 'pid': rw.get('pid', 0), 'is_active': is_fg, 'bounds': rw.get('bounds', [0, 0, 0, 0]), 'hwnd': rw.get('hwnd', 0)})
            except Exception as e:
                log.debug(f'Failed to fetch open windows in observer: {e}')
        screenshot_path = None
        if take_screenshot and ctrl:
            try:
                ts = int(time.time() * 1000)
                path = f'screenshots/obs_{ts}.png'
                ctrl.screenshot(save_path=path)
                screenshot_path = path
            except Exception as e:
                log.debug(f'Screenshot capture failed: {e}')
        observation = ScreenObservation(active_application=act_app or 'Desktop', current_location=location, visible_targets=visible_targets, dialogs=dialogs, observation_timestamp=time.time(), state_confidence=0.95 if visible_targets else 0.85, screenshot_path=screenshot_path, screen_dimensions={'width': w, 'height': h}, cursor_position=cursor_pos, focused_text=focused_text, open_windows=open_windows, summary=f"Active: {act_app} at '{location}'. Windows: {len(open_windows)}. Targets: {len(visible_targets)}.")
        self._last_observation = observation
        return observation

    def find_target_by_name(self, target_name: str, observation: Optional[ScreenObservation]=None) -> Optional[VisibleTarget]:
        '''Searches visible targets in observation for element matching target_name.'''

        obs = observation or self._last_observation
        if not obs:
            return
        clean_query = target_name.strip().lower()
        for t in obs.visible_targets:
            if t.label.strip().lower() != clean_query:
                continue
            return t
        for t in obs.visible_targets:
            if clean_query not in t.label.strip().lower():
                continue
            return t


_global_observer: Optional[VisualTaskObserver] = None

def get_visual_task_observer() -> VisualTaskObserver:
    global _global_observer
    if _global_observer is None:
        _global_observer = VisualTaskObserver()
    return _global_observer

# WARNING: Decompyle incomplete
