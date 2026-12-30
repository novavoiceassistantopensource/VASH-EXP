'''
core/agent/recovery.py — Autonomous failure recovery, alternate locators, and fallback routing.
'''

import time
import logging
from typing import (Optional, Dict, Any, Tuple)
from core.agent.schema import (Action, ActionStep, StepStatus, Target, TargetType)
from core.agent.verifier import VerificationResult, FailureType
from core.perception.observer import ComputerObserver, get_computer_observer
from core.computer.controller import ComputerController, get_computer_controller
log = logging.getLogger('Core.Agent.Recovery')

class RecoveryEngine:
    '''Provides automated multi-tier recovery strategies when actions or verifications fail.'''

    ''
    ''
    ''
    def __init__(self, observer: Optional[ComputerObserver]=None, controller: Optional[ComputerController]=None, max_retries: int=3):
        self.observer = observer or get_computer_observer()
        self.controller = controller or get_computer_controller()
        self.max_retries = max_retries

    def attempt_recovery(self, step: ActionStep, v_result: VerificationResult) -> Tuple[bool, Optional[Action], str]:
        '''
        Attempts to generate an adjusted recovery Action.
        Returns (can_retry: bool, alternate_action: Optional[Action], explanation: str).
        '''

        step.recovery_attempts += 1
        if step.recovery_attempts > self.max_retries:
            msg = f"Maximum recovery attempts ({self.max_retries}) reached for '{step.action.action}'. Blocked: {v_result.reason}"
            log.warning(msg)
            return False, None, msg
        log.info(f'🔄 [RECOVERY ATTEMPT {step.recovery_attempts}/{self.max_retries}] Cause: {v_result.failure_type} ({v_result.reason})')
        act = step.action
        act_name = act.action.lower()
        if act_name in ('click', 'double_click'):
            target_name = act.target.name if act.target else ''
            if not target_name:
                return (False, None, 'No target name specified for recovery.')
            log.info(f"Recovery Tier 2: Attempting visual location for '{target_name}'...")
            fresh_state = self.observer.observe(force_fresh=True, take_screenshot=True)
            vis_loc = self.observer.vision_grounder.locate_target_visually(self.controller.screenshot(), target_name)
            if vis_loc and vis_loc.get('found'):
                vx, vy = vis_loc['x'], vis_loc['y']
                log.info(f"✅ Vision recovery found target '{target_name}' at ({vx}, {vy})")
                alt_action = Action(action=act.action, target=Target(type=TargetType.COORDINATES, name=target_name, x=vx, y=vy), params={'button': 'left'})
                return True, alt_action, f'Recovered target location via visual grounding at ({vx}, {vy}).'
            if any((term in target_name.lower() for term in ('save', 'ok', 'yes', 'confirm', 'submit', 'enter'))):
                alt_action = Action(action='press_key', params={'key': 'enter'})
                return True, alt_action, f"Attempting keyboard fallback (Enter) for '{target_name}'."
        if act_name == 'open_app':
            app_name = act.params.get('app_name') or (act.target.name if act.target else '')
            log.info(f"Recovery for open_app: waiting 2.0s for '{app_name}' startup...")
            time.sleep(2.0)
            if self.controller.detect_running_app(app_name):
                alt_action = Action(action='focus_window', params={'window_title': app_name})
                return True, alt_action, f"Application '{app_name}' detected. Focusing window."
            alt_action = Action(action='open_app', params={'app_name': app_name})
            return True, alt_action, f"Retrying launch for '{app_name}'."
        if act_name == 'focus_window':
            log.info('Recovery for focus_window: cycling with Alt+Tab...')
            alt_action = Action(action='hotkey', params={'keys': 'alt+tab'})
            return True, alt_action, 'Cycling windows with Alt+Tab to restore focus.'
        time.sleep(0.5)
        return True, act, f"Retrying action '{act_name}' after momentary pause."


