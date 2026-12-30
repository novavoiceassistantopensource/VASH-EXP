'''
core/perception/ui_tree.py — Windows UI Automation (UIA) tree crawler, element filtering, and normalizer.
'''

import logging
from typing import (List, Optional, Dict, Any)
import uiautomation as auto
from core.perception.state import UIElement
log = logging.getLogger('Core.Perception.UITree')
CONTROL_TYPE_NAMES = {auto.ControlType.ButtonControl: 'Button', auto.ControlType.EditControl: 'Edit', auto.ControlType.CheckBoxControl: 'CheckBox', auto.ControlType.RadioButtonControl: 'RadioButton', auto.ControlType.ComboBoxControl: 'ComboBox', auto.ControlType.HyperlinkControl: 'Hyperlink', auto.ControlType.MenuItemControl: 'MenuItem', auto.ControlType.TabItemControl: 'TabItem', auto.ControlType.ListItemControl: 'ListItem', auto.ControlType.TreeItemControl: 'TreeItem', auto.ControlType.DocumentControl: 'Document', auto.ControlType.CustomControl: 'Custom', auto.ControlType.TextControl: 'Text', auto.ControlType.WindowControl: 'Window', auto.ControlType.PaneControl: 'Pane', auto.ControlType.GroupControl: 'Group', auto.ControlType.MenuBarControl: 'MenuBar', auto.ControlType.ToolBarControl: 'ToolBar', auto.ControlType.ScrollBarControl: 'ScrollBar'}
ACTIONABLE_TYPES = {auto.ControlType.ButtonControl, auto.ControlType.EditControl, auto.ControlType.CheckBoxControl, auto.ControlType.RadioButtonControl, auto.ControlType.ComboBoxControl, auto.ControlType.HyperlinkControl, auto.ControlType.MenuItemControl, auto.ControlType.TabItemControl, auto.ControlType.ListItemControl, auto.ControlType.TreeItemControl, auto.ControlType.DocumentControl}

class UITreeInspector:
    '''Extracts and normalizes Windows UI Automation accessibility elements.'''

    def __init__(self, max_depth: int=6, max_elements: int=80):
        self.max_depth = max_depth
        self.max_elements = max_elements

    def get_focused_window_control(self) -> Optional[auto.Control]:
        '''Gets UIAutomation Control corresponding to the active foreground window.'''

        try:
            return auto.GetForegroundControl()
        except Exception as e:
            log.debug(f'Failed to get foreground control: {e}')

    def crawl_window(self, hwnd_or_control: Optional[Any]=None) -> List[UIElement]:
        '''
        Crawls the accessibility tree of the target window (or foreground window by default)
        and returns a list of normalized interactable UIElements.
        '''

        target_root = None
        try:
            if isinstance(hwnd_or_control, int):
                target_root = auto.ControlFromHandle(hwnd_or_control)
            elif isinstance(hwnd_or_control, auto.Control):
                target_root = hwnd_or_control
            else:
                target_root = self.get_focused_window_control()
            if not target_root:
                target_root = auto.GetRootControl()
        except Exception as e:
            log.warning(f'Error accessing root control: {e}')
            return []
        elements = []
        def _traverse(ctrl: auto.Control, depth: int):
            if depth > self.max_depth or len(elements) >= self.max_elements:
                return
            try:
                rect = ctrl.BoundingRectangle
                if rect:
                    if rect.width() <= 0 and rect.height() <= 0:
                        return
                if rect.right <= 0 or rect.bottom <= 0:
                    return
                ctrl_type = ctrl.ControlType
                name = (ctrl.Name or '').strip()
                auto_id = (ctrl.AutomationId or '').strip()
                class_name = (ctrl.ClassName or '').strip()
                is_actionable = ctrl_type in ACTIONABLE_TYPES or ctrl.IsInvokePatternAvailable()
                is_text_informative = ctrl_type == auto.ControlType.TextControl and len(name) > 1 and depth <= 3
                if is_actionable or is_text_informative:
                    is_pass = False
                try:
                    is_pass = bool(getattr(ctrl, 'IsPassword', False))
                except Exception:
                    pass
                else:
                    val_str = None
            except Exception as ex:
                log.debug(f'Traversal node exception: {ex}')
            children = ctrl.GetChildren()
            for child in children:
                _traverse(child, depth + 1)

        _traverse(target_root, 0)
        return elements

    def find_element(self, query: str, hwnd: Optional[int]=None) -> Optional[UIElement]:
        '''Finds element matching query by exact name, substring, or automation_id.'''

        elements = self.crawl_window(hwnd)
        q_lower = query.strip().lower()
        for el in elements:
            if el.name.lower() != q_lower:
                continue
            return el
        for el in elements:
            if el.automation_id.lower() != q_lower:
                continue
            return el
        for el in elements:
            if q_lower not in el.name.lower():
                continue
            return el
        for el in elements:
            if not any((word in el.name.lower() for word in q_lower.split() if len(word) > 2)):
                continue
            return el


