'''
core/task_orchestrator/state_verifier.py — State Transition Verifier & Observation Trigger Policy.
Evaluates screen state transitions before and after visual computer actions,
detects UI loading states, missed clicks, unexpected dialogs, and triggers observation rules.
Strictly adheres to Section 7 and Section 8 of NOVA Visual Computer Control specification.
'''

import re
import time
import logging
from typing import (Dict, List, Optional, Any, Tuple)
from core.task_orchestrator.models import (ScreenObservation, VisualActionStep, StateTransitionRecord, TaskContext)
log = logging.getLogger('Core.TaskOrchestrator.StateVerifier')

class ObservationTriggerPolicy:
    '''
    Implements Section 7 observation trigger rules.
    Determines when fresh screenshots/screen observations are strictly required.
    '''

    OBSERVATION_TRIGGER_TOOLS = {'desktop', 'file_op', 'open_app', 'screenshot', 'show_desktop', 'take_screenshot'}
    OBSERVATION_TRIGGER_OPERATIONS = {'cut', 'copy', 'drag', 'move', 'click', 'paste', 'delete', 'right_click', 'double_click'}
    @classmethod
    def should_observe_after(cls, action: VisualActionStep, is_last_in_group: bool=True) -> bool:
        '''
        Returns True if a screen observation is mandatory immediately following this action.
        Allows grouped batching for short keyboard sequences while enforcing observation on clicks,
        app changes, navigation, and group endpoints.
        '''

        if getattr(action, 'requires_observation_after', None) is False:
            return False
        tool_clean = str(action.tool or '').lower()
        op_clean = str(action.operation or '').lower()
        if tool_clean in cls.OBSERVATION_TRIGGER_TOOLS:
            return True
        if op_clean in ('click', 'double_click', 'right_click') or tool_clean in ('click', 'mouse'):
            return True
        key_arg = str((action.arguments or {}).get('key', '')).lower()
        if any((f'{k}+' in key_arg for k in ('win', 'alt+tab', 'win+r', 'esc', 'ctrl+shift+delete') if k == key_arg)):
            return True
        if any((w in str(action.arguments).lower() for w in ('cut', 'copy', 'paste', 'delete', 'move') if w in op_clean)):
            return is_last_in_group
        if tool_clean in ('keyboard', 'press_key', 'type'):
            return is_last_in_group
        return is_last_in_group


class StateTransitionVerifier:
    '''
    Implements Section 8: State Transition Verification.
    Verifies that the actual screen transition matches the expected state.
    Distinguishes tool return status from factual UI outcome.
    '''

    @classmethod
    def verify_transition(cls, action: VisualActionStep, pre_state: Optional[ScreenObservation], post_state: Optional[ScreenObservation], tool_raw_result: str) -> StateTransitionRecord:
        """
        Compares pre-action and post-action screen observations against the action's expected_state.
        Returns a detailed StateTransitionRecord with verification outcome and notes.
        """

        pre_sum = pre_state.format_summary_for_planner() if pre_state else 'Initial State'
        post_sum = post_state.format_summary_for_planner() if post_state else 'Unobserved Post-Action State'
        intended = f'{action.tool}.{action.operation}({action.arguments})' if action.operation else f'{action.tool}({action.arguments})'
        expected = action.expected_state or 'Action completed without error'
        tool_res_lower = tool_raw_result.lower() if tool_raw_result else ''
        if 'error' in tool_res_lower or 'exception' in tool_res_lower or 'failed' in tool_res_lower:
            return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=False, verification_notes=f'Tool execution failed: {tool_raw_result}')
        if post_state is None:
            return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=True, verification_notes='Post-observation deferred for safe action group.')
        exp_lower = expected.lower()
        post_app_lower = post_state.active_application.lower()
        post_loc_lower = post_state.current_location.lower()
        if post_state.dialogs:
            if not any((d.lower() in exp_lower for d in post_state.dialogs)):
                pre_dialogs = pre_state.dialogs if pre_state else []
                new_dialogs = [d for d in post_state.dialogs if d not in pre_dialogs]
                if new_dialogs:
                    return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=False, verification_notes=f'Unexpected modal dialog or alert blocked screen: {', '.join(new_dialogs)}')
        open_match = re.search('([\\w\\s\\.-]+?)\\s+(?:is\\s+open|is\\s+visible|is\\s+active|is\\s+displayed|launched|opened|loaded)', exp_lower)
        if open_match:
            expected_entity = open_match.group(1).strip()
            if expected_entity not in ('the', 'this', 'new', 'current'):
                entity_tokens = [tok for tok in re.split('[\\s\\-_]+', expected_entity) if len(tok) > 2]
                observed_tokens = re.split('[\\s\\-_]+', post_app_lower) + re.split('[\\s\\-_]+', post_loc_lower) + [t.label.lower() for t in post_state.visible_targets]
                entity_matched = any(((tok,)((obs_tok in tok for obs_tok in observed_tokens if tok in obs_tok)) for tok in entity_tokens)) if entity_tokens else expected_entity in post_loc_lower or expected_entity in post_app_lower
                if entity_matched:
                    return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=True, verification_notes=f"State transition confirmed: '{expected_entity}' observed in foreground interface.")
                return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=False, verification_notes=f"Expected {expected_entity.title()} to be open or visible, but active interface is '{post_state.active_application}' [{post_state.current_location}].")
        app_match = re.search('(\\w+)\\s+(?:is\\s+open|is\\s+visible|launched|opened)', exp_lower)
        if app_match:
            target_app = app_match.group(1).lower()
            if target_app in post_app_lower or target_app in post_loc_lower:
                return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=True, verification_notes=f"Application '{target_app}' confirmed active.")
            return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=False, verification_notes=f"Expected application '{target_app}' to be visible, but active app is '{post_state.active_application}'.")
        if any((term in exp_lower for term in ('visible', 'selected', 'located', 'found', 'pasted'))):
            desc = action.target_description.lower() if action.target_description else ''
            target_found = any((t.label.lower() in desc for t in post_state.visible_targets if t.label.lower() in exp_lower or desc))
            if target_found or not post_state.visible_targets:
                return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=True, verification_notes='Target visual presence confirmed in post-action observation.')
            if 'not found' not in exp_lower and 'missing' not in exp_lower:
                return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=False, verification_notes=f"Target element expected in state '{expected}' was not observed among visible targets.")
        is_success = 'error' not in tool_raw_result.lower() and 'failed' not in tool_raw_result.lower()
        if is_success:
            return StateTransitionRecord(step_or_action_id=action.action_id, previous_state_summary=pre_sum, intended_action=intended, action_result=tool_raw_result, expected_state=expected, actual_state_summary=post_sum, transition_verified=is_success, verification_notes='Action executed and verified by tool execution output.')
        return None(step_or_action_id=None, previous_state_summary=None, intended_action=None, action_result=None, expected_state=None, actual_state_summary=None, transition_verified=None, verification_notes=f'Action failed: {tool_raw_result}')


# WARNING: Decompyle incomplete
