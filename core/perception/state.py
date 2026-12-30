'''
core/perception/state.py — Normalized ComputerState and UIElement models.
'''

import time
from dataclasses import (dataclass, field, asdict)
from typing import (List, Dict, Optional, Any)

@dataclass
class UIElement:
    '''Represents a normalized interactable UI control in the accessibility tree.'''

    id: str
    name: str
    control_type: str
    enabled: bool = True
    visible: bool = True
    bounds: List[int] = field(default_factory=(lambda: [0, 0, 0, 0]))
    center: List[int] = field(default_factory=(lambda: [0, 0]))
    automation_id: str = ''
    class_name: str = ''
    selected: bool = False
    value: Optional[str] = None
    is_password: bool = False
    handle: Optional[int] = None
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.is_password:
            d['value'] = '********'
            d['name'] = '[PASSWORD FIELD]'
        return d


@dataclass
class ComputerState:
    '''Unified snapshot of laptop perception at a single point in time.'''

    timestamp: float = field(default_factory=time.time)
    active_window: Optional[Dict[str, Any]] = None
    active_application: str = 'Unknown'
    windows: List[Dict[str, Any]] = field(default_factory=list)
    screen: Dict[str, Any] = field(default_factory=dict)
    cursor: Dict[str, int] = field(default_factory=(lambda: {'x': 0, 'y': 0}))
    ui_elements: List[UIElement] = field(default_factory=list)
    screenshot_path: Optional[str] = None
    def to_dict(self, max_elements: int=50) -> Dict[str, Any]:
        '''Returns JSON-serializable dictionary with compact UI element representation.'''

        return {'timestamp': self.timestamp, 'active_window': self.active_window.get('title', 'None') if self.active_window else 'None', 'active_application': self.active_application, 'windows': [w.get('title', '') for w in self.windows[:10]], 'screen': self.screen, 'cursor': self.cursor, 'ui_elements': [el.to_dict() for el in self.ui_elements[:max_elements]], 'element_count': len(self.ui_elements), 'screenshot_path': self.screenshot_path}

    def format_summary_for_planner(self, max_elements: int=35) -> str:
        '''Compact text representation formatted for fast LLM reasoning.'''

        act_win = self.active_window.get('title', 'Desktop') if self.active_window else 'Desktop'
        lines = [f'Active Window: [{act_win}] (App: {self.active_application})', f'Cursor Position: ({self.cursor['x']}, {self.cursor['y']})', f'Interactable Elements ({len(self.ui_elements)} total):']
        for idx, el in enumerate(self.ui_elements[:max_elements], 1):
            val_str = f" value='{el.value}'" if el.value else ''
            lines.append(f'  [{idx}] {el.control_type} "{el.name}" center=({el.center[0]},{el.center[1]}){val_str}')
        if len(self.ui_elements) > max_elements:
            lines.append(f'  ... and {len(self.ui_elements) - max_elements} more controls.')
        return '\n'.join(lines)


