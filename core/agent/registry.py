'''
core/agent/registry.py — Controlled Action Registry and Risk Classification for the Computer-Use Agent.
'''

import logging
from typing import (Dict, List, Optional, Any, Callable)
from core.agent.schema import (Action, Target, TargetType, RiskLevel)
log = logging.getLogger('Core.Agent.Registry')

class ActionDefinition:
    '''Metadata specification for a registered computer action.'''

    ''
    ''
    ''
    ''
    def __init__(self, name: str, description: str, risk_level: RiskLevel, required_params: Optional[List[str]]=None, optional_params: Optional[List[str]]=None, allowed_target_types: Optional[List[TargetType]]=None, validator: Optional[Callable[[Dict[str, Any]], bool]]=None):
        self.name = name
        self.description = description
        self.risk_level = risk_level
        self.required_params = required_params or []
        self.optional_params = optional_params or []
        self.allowed_target_types = allowed_target_types or [TargetType.NONE]
        self.validator = validator


class ActionRegistry:
    '''Maintains valid action schemas, risk levels, and validation policies.'''

    _registry: Dict[str, ActionDefinition] = {}
    @classmethod
    def register(cls, action_def: ActionDefinition):
        cls._registry[action_def.name.lower()] = action_def

    @classmethod
    def get(cls, action_name: str) -> Optional[ActionDefinition]:
        return cls._registry.get(action_name.strip().lower())

    @classmethod
    def list_actions(cls) -> List[Dict[str, Any]]:
        return [{'action': defn.name, 'description': defn.description, 'risk_level': defn.risk_level.value, 'required_params': defn.required_params, 'optional_params': defn.optional_params} for defn in cls._registry.values()]

    @classmethod
    def validate_action(cls, action_dict: Dict[str, Any]) -> Action:
        '''
        Validates raw dictionary into a strictly typed Action object.
        Raises ValueError if action is unknown or missing required parameters.
        '''

        raw_name = action_dict.get('action', '').strip().lower()
        if not raw_name:
            raise ValueError("Action dictionary missing 'action' field.")
        defn = cls.get(raw_name)
        if not defn:
            raise ValueError(f"Unauthorized or unknown action: '{raw_name}'. Only registered actions are permitted.")
        params = action_dict.get('params', {})
        if not isinstance(params, dict):
            params = {}
        for req in defn.required_params:
            if req in params:
                continue
            if req in action_dict:
                continue
            raise ValueError(f"Action '{raw_name}' missing required parameter: '{req}'")
        raw_target = action_dict.get('target')
        target_obj = None
        if isinstance(raw_target, dict):
            target_obj = Target(type=raw_target.get('type', TargetType.NONE), name=raw_target.get('name'), x=raw_target.get('x'), y=raw_target.get('y'), description=raw_target.get('description'))
        elif isinstance(raw_target, str):
            target_obj = Target(type=TargetType.UI_ELEMENT, name=raw_target)
        for opt in defn.optional_params + defn.required_params:
            if opt not in action_dict:
                continue
            if opt not in params:
                params[opt] = action_dict[opt]
        risk = defn.risk_level
        req_confirm = risk in (RiskLevel.HIGH, RiskLevel.CRITICAL)
        confirm_msg = None
        if req_confirm:
            confirm_msg = action_dict.get('confirmation_prompt') or f'NOVA requires confirmation to execute {raw_name} on {target_obj.name if target_obj else 'system'}.'
        return Action(action=raw_name, target=target_obj, params=params, risk_level=risk, requires_confirmation=req_confirm, confirmation_prompt=confirm_msg, expected_outcome=action_dict.get('expected_outcome'))


_STANDARD_ACTIONS = [ActionDefinition('click', 'Clicks target UI element or coordinates', RiskLevel.LOW, optional_params=['button', 'clicks', 'x', 'y'], allowed_target_types=[TargetType.UI_ELEMENT, TargetType.COORDINATES]), ActionDefinition('double_click', 'Double-clicks target UI element or coordinates', RiskLevel.LOW, optional_params=['x', 'y'], allowed_target_types=[TargetType.UI_ELEMENT, TargetType.COORDINATES]), ActionDefinition('right_click', 'Right-clicks target UI element or coordinates', RiskLevel.LOW, optional_params=['x', 'y'], allowed_target_types=[TargetType.UI_ELEMENT, TargetType.COORDINATES]), ActionDefinition('move_mouse', 'Moves mouse to target coordinates', RiskLevel.LOW, required_params=['x', 'y']), ActionDefinition('drag', 'Drags from start coordinates to end coordinates', RiskLevel.LOW, required_params=['start_x', 'start_y', 'end_x', 'end_y']), ActionDefinition('scroll', 'Scrolls up or down', RiskLevel.LOW, required_params=['clicks'], optional_params=['x', 'y']), ActionDefinition('type', 'Types text into active or target control', RiskLevel.LOW, required_params=['text'], optional_params=['use_clipboard']), ActionDefinition('press_key', 'Presses a single key', RiskLevel.LOW, required_params=['key'], optional_params=['repeat']), ActionDefinition('hotkey', 'Triggers keyboard shortcut (e.g. ctrl+c, alt+tab)', RiskLevel.LOW, required_params=['keys']), ActionDefinition('wait', 'Pauses execution for specified seconds', RiskLevel.LOW, required_params=['seconds']), ActionDefinition('open_app', 'Launches application or tool', RiskLevel.LOW, required_params=['app_name']), ActionDefinition('close_app', 'Closes application window or process', RiskLevel.LOW, required_params=['app_name']), ActionDefinition('focus_window', 'Brings window to foreground', RiskLevel.LOW, required_params=['window_title']), ActionDefinition('minimize_window', 'Minimizes window', RiskLevel.LOW, optional_params=['window_title']), ActionDefinition('maximize_window', 'Maximizes window', RiskLevel.LOW, optional_params=['window_title']), ActionDefinition('restore_window', 'Restores window geometry', RiskLevel.LOW, optional_params=['window_title']), ActionDefinition('move_window', 'Moves and resizes window', RiskLevel.LOW, required_params=['x', 'y', 'width', 'height'], optional_params=['window_title']), ActionDefinition('close_window', 'Closes active or specified window', RiskLevel.LOW, optional_params=['window_title']), ActionDefinition('screenshot', 'Captures full screen or region', RiskLevel.LOW, optional_params=['save_path', 'region']), ActionDefinition('find_element', 'Searches for element on screen', RiskLevel.LOW, required_params=['name']), ActionDefinition('read_screen', 'Reads and explains active screen text', RiskLevel.LOW, optional_params=['query']), ActionDefinition('open_url', 'Opens website in default browser', RiskLevel.LOW, required_params=['url']), ActionDefinition('set_volume', 'Sets system speaker volume level (0-100)', RiskLevel.LOW, required_params=['level']), ActionDefinition('set_brightness', 'Sets screen brightness level (0-100)', RiskLevel.LOW, required_params=['level']), ActionDefinition('run_process', 'Runs system executable or tool', RiskLevel.MEDIUM, required_params=['command']), ActionDefinition('terminate_process', 'Terminates background process by name or PID', RiskLevel.MEDIUM, required_params=['process_name']), ActionDefinition('create_folder', 'Creates a directory', RiskLevel.LOW, required_params=['folder_path']), ActionDefinition('create_file', 'Creates a new file with optional content', RiskLevel.LOW, required_params=['file_path'], optional_params=['content']), ActionDefinition('move_file', 'Moves file or directory to target location', RiskLevel.MEDIUM, required_params=['source', 'destination']), ActionDefinition('copy_file', 'Copies file or directory to target location', RiskLevel.LOW, required_params=['source', 'destination']), ActionDefinition('rename_file', 'Renames file or directory', RiskLevel.MEDIUM, required_params=['old_path', 'new_name']), ActionDefinition('delete_file', 'Deletes file (moved to Recycle Bin safely)', RiskLevel.HIGH, required_params=['path']), ActionDefinition('send_message', 'Sends WhatsApp or chat message', RiskLevel.HIGH, required_params=['recipient', 'message']), ActionDefinition('send_email', 'Sends email to recipient', RiskLevel.HIGH, required_params=['to', 'subject', 'body']), ActionDefinition('submit_form', 'Submits web or application form', RiskLevel.HIGH, optional_params=['form_id']), ActionDefinition('lock_system', 'Locks Windows workstation', RiskLevel.LOW), ActionDefinition('shutdown', 'Shuts down computer', RiskLevel.HIGH), ActionDefinition('restart', 'Restarts computer', RiskLevel.HIGH)]
for _act in _STANDARD_ACTIONS:
    ActionRegistry.register(_act)
