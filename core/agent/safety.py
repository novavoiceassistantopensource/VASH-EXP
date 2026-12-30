'''
core/agent/safety.py — Action risk evaluation, confirmation gates, and cancellation support.
'''

import time
import logging
from typing import (Optional, Callable, Dict, Any)
from core.agent.schema import Action, RiskLevel
from core.context.session_context import get_session
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Core.Agent.Safety')

class SafetyPolicy:
    '''Evaluates action safety, intercepts high-risk operations, and checks for user aborts.'''

    def __init__(self, confirmation_handler: Optional[Callable[[Action], bool]]=None):
        self.confirmation_handler = confirmation_handler or self._default_confirmation_handler

    def is_cancelled(self) -> bool:
        '''Checks if user or system requested cancellation.'''

        session = get_session()
        if session and session.tool_cancel_flag.is_set():
            return True
        return False

    def check_safety(self, action: Action) -> tuple[bool, Optional[str]]:
        '''
        Evaluates whether action is safe to execute.
        Returns (is_allowed: bool, rejection_reason: Optional[str]).
        '''

        if self.is_cancelled():
            return (False, 'Action cancelled by user interrupt.')
        if action.risk_level == RiskLevel.LOW:
            return (True, None)
        if action.risk_level == RiskLevel.MEDIUM:
            log.info(f"⚠️ [SAFETY] Executing Medium-Risk action: '{action.action}' on target '{action.target.name if action.target else 'None'}'")
            return (True, None)
        if action.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL) or action.requires_confirmation:
            log.warning(f"🛑 [SAFETY GATE] High-Risk action encountered: '{action.action}'. Triggering confirmation gate...")
            confirmed = self.confirmation_handler(action)
            if confirmed:
                log.info(f"✅ User confirmed high-risk action '{action.action}'.")
                return (True, None)
            log.warning(f"❌ User declined or aborted high-risk action '{action.action}'.")
            return False, f"Action '{action.action}' was rejected or not confirmed by user."
        return (True, None)

    def _default_confirmation_handler(self, action: Action) -> bool:
        '''
        Emits UI confirmation event and evaluates user confirmation.
        In test or auto-approved environments without interactive UI, can check pre-approved flags.
        '''

        prompt = action.confirmation_prompt or f'NOVA needs confirmation to execute: {action.action}'
        log.info(f'📢 [CONFIRMATION PROMPT]: {prompt}')
        safe_bridge_emit('confirmationRequired', {'action': action.action, 'prompt': prompt, 'risk_level': action.risk_level.value, 'target': action.target.to_dict() if action.target else None})
        if action.params.get('user_confirmed'):
            return True
        return False


