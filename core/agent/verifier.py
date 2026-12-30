'''
core/agent/verifier.py — State verification engine checking pre- vs. post-action state transitions.
'''

import os
import time
import logging
from typing import (Dict, Optional, Any)
from dataclasses import dataclass
from core.agent.schema import (Action, Target, TargetType)
from core.perception.state import ComputerState
from core.computer.controller import ComputerController, get_computer_controller
log = logging.getLogger('Core.Agent.Verifier')

class FailureType:
    WRONG_TARGET = 'wrong_target'
    ACTION_FAILED = 'action_failed'
    UI_CHANGED = 'ui_changed'
    APP_NOT_READY = 'app_not_ready'
    PERMISSION_DIALOG = 'permission_dialog'
    TIMEOUT = 'timeout'
    UNKNOWN = 'unknown'

@dataclass
class VerificationResult:
    passed: bool
    reason: str
    failure_type: Optional[str] = None
    suggested_recovery: Optional[str] = None

class StateVerifier:
    '''Verifies that an executed action produced the intended computer state transition.'''

    def __init__(self, controller: Optional[ComputerController]=None):
        self.controller = controller or get_computer_controller()

    def verify_action(self, action: Action, pre_state: ComputerState, post_state: ComputerState, action_result: Optional[str]=None) -> VerificationResult:
        '''Evaluates whether the executed action successfully achieved its expected outcome.'''

        act_name = action.action.lower()
        if act_name == 'open_app':
            app_target = action.params.get('app_name') or (action.target.name if action.target else '')
            app_clean = app_target.lower()
            pid = self.controller.detect_running_app(app_clean)
            win_match = any((app_clean in w.get('process_name', '').lower() for w in post_state.windows if app_clean in w.get('title', '').lower()))
            if pid or win_match:
                return VerificationResult(True, f"Application '{app_target}' is active.")
            return VerificationResult(False, f"Application '{app_target}' did not launch or window did not appear.", failure_type=FailureType.APP_NOT_READY, suggested_recovery='retry_with_start_menu')
        if act_name in ('close_app', 'close_window'):
            target_name = action.params.get('app_name') or action.params.get('window_title') or (action.target.name if action.target else '')
            target_lower = target_name.lower()
            if target_lower:
                still_open = any((target_lower in w.get('title', '').lower() for w in post_state.windows))
                if not still_open:
                    return VerificationResult(True, f"Window/Application '{target_name}' closed successfully.")
                return VerificationResult(False, f"Window '{target_name}' is still visible.", failure_type=FailureType.ACTION_FAILED, suggested_recovery='force_terminate_process')
            return VerificationResult(True, 'Window closed.')
        if act_name == 'focus_window':
            target_title = action.params.get('window_title') or (action.target.name if action.target else '')
            curr_win = post_state.active_window
            if curr_win and target_title.lower() in curr_win.get('title', '').lower():
                return VerificationResult(True, f"Window '{target_title}' is focused.")
            return VerificationResult(False, f"Active window is '{curr_win.get('title') if curr_win else 'None'}', expected '{target_title}'.", failure_type=FailureType.WRONG_TARGET, suggested_recovery='retry_focus_with_alt_tab')
        if act_name == 'create_file':
            p = action.params.get('file_path', '')
            if p and os.path.exists(p):
                return VerificationResult(True, f"File exists at '{p}'.")
            return VerificationResult(False, f"File was not found at '{p}'.", failure_type=FailureType.ACTION_FAILED)
        if act_name == 'create_folder':
            p = action.params.get('folder_path', '')
            if p and os.path.isdir(p):
                return VerificationResult(True, f"Folder exists at '{p}'.")
            return VerificationResult(False, f"Folder was not created at '{p}'.", failure_type=FailureType.ACTION_FAILED)
        if act_name == 'delete_file':
            p = action.params.get('path', '')
            if p and not os.path.exists(p):
                return VerificationResult(True, f"File at '{p}' was deleted.")
            return VerificationResult(False, f"File at '{p}' still exists.", failure_type=FailureType.ACTION_FAILED)
        if act_name == 'move_file':
            src = action.params.get('source', '')
            dst = action.params.get('destination', '')
            if not os.path.exists(src):
                if os.path.exists(dst):
                    return VerificationResult(True, f"File successfully moved to '{dst}'.")
            return VerificationResult(False, 'Move verification failed: source still present or destination missing.', failure_type=FailureType.ACTION_FAILED)
        if act_name in ('click', 'double_click', 'right_click'):
            if action.expected_outcome and 'close' in action.expected_outcome.lower() and pre_state.active_window != post_state.active_window:
                return VerificationResult(True, 'Dialog state changed as expected.')
            return VerificationResult(True, 'Click executed.')
        if act_name in ('type', 'press_key', 'hotkey', 'scroll', 'wait'):
            return VerificationResult(True, f"Action '{act_name}' executed.")
        return VerificationResult(True, 'Action executed.')


