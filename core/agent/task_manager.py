'''
core/agent/task_manager.py — Master Agent Loop: OBSERVE -> PLAN -> ACT -> OBSERVE -> VERIFY -> RECOVER.
'''

import time
import uuid
import logging
from typing import (Dict, List, Optional, Any, Callable)
from core.agent.schema import (Action, ActionStep, ActionPlan, StepStatus)
from core.agent.planner import AgentPlanner
from core.agent.executor import ActionExecutor
from core.agent.verifier import StateVerifier, VerificationResult
from core.agent.recovery import RecoveryEngine
from core.agent.safety import SafetyPolicy
from core.agent.audit import TaskAuditLogger
from core.perception.observer import ComputerObserver, get_computer_observer
from core.computer.controller import ComputerController, get_computer_controller
from core.bridge.emitters import safe_bridge_emit
from core.context.session_context import get_session
log = logging.getLogger('Core.Agent.TaskManager')

class ComputerUseAgent:
    '''
    Autonomous Windows Computer-Use Agent executing the closed-loop cycle:
    OBSERVE -> PLAN -> ACT -> OBSERVE -> VERIFY -> RECOVER -> REPORT
    '''

    ''
    ''
    ''
    ''
    def __init__(self, controller: Optional[ComputerController]=None, observer: Optional[ComputerObserver]=None, max_steps: int=15, task_timeout: float=180.0):
        self.controller = controller or get_computer_controller()
        self.observer = observer or get_computer_observer()
        self.planner = AgentPlanner()
        self.executor = ActionExecutor(self.controller, self.observer)
        self.verifier = StateVerifier(self.controller)
        self.recovery = RecoveryEngine(self.observer, self.controller)
        self.safety = SafetyPolicy()
        self.max_steps = max_steps
        self.task_timeout = task_timeout

    def run_goal(self, goal: str, progress_callback: Optional[Callable[[str], None]]=None) -> Dict[str, Any]:
        '''
        Executes a natural language goal through the autonomous perception-planning-verification loop.
        Returns final execution report dictionary.
        '''

        task_id = str(uuid.uuid4())[:8]
        audit = TaskAuditLogger(task_id, goal)
        start_time = time.time()
        log.info(f"🚀 [NOVA COMPUTER AGENT] Starting Goal ({task_id}): '{goal}'")
        safe_bridge_emit('agentTaskStart', {'task_id': task_id, 'goal': goal})
        if progress_callback:
            progress_callback(f"Understanding goal: '{goal}'...")
        step_history = []
        is_completed = False
        final_message = ''
        session = get_session()
        if session:
            session.tool_cancel_flag.clear()
        for step_num in range(1, self.max_steps + 1):
            step_start = time.time()
            if time.time() - start_time > self.task_timeout:
                final_message = f'Task timed out after {self.task_timeout}s.'
                log.warning(final_message)
                break
            if self.safety.is_cancelled():
                final_message = 'Task cancelled by user interrupt.'
                log.info(f'🛑 [AGENT CANCELLED] {final_message}')
                break
            if progress_callback:
                progress_callback(f'Observing computer state (Step {step_num})...')
            pre_state = self.observer.observe(force_fresh=True)
            action = self.planner.plan_next_step(goal, pre_state, step_history, step_num)
            if not action:
                is_completed = True
                final_message = f"Goal completed successfully: '{goal}'"
                log.info(f'🎯 [GOAL COMPLETED] {final_message}')
                break
            step = ActionStep(step_id=step_num, action=action)
            safe_bridge_emit('agentStep', {'step': step_num, 'action': action.action, 'target': action.target.name if action.target else None, 'params': action.params})
            allowed, safety_reason = self.safety.check_safety(action)
            if not allowed:
                step.status = StepStatus.CANCELLED
                step.error = safety_reason
                audit.record_step(step)
                final_message = f'Safety block: {safety_reason}'
                break
            step.status = StepStatus.EXECUTING
            if progress_callback:
                target_desc = f" on '{action.target.name}'" if action.target and action.target.name else ''
                progress_callback(f'Executing {action.action}{target_desc}...')
            success, act_result = self.executor.execute(action)
            step.result = act_result
            time.sleep(0.4)
            post_state = self.observer.observe(force_fresh=True)
            step.status = StepStatus.VERIFYING
            v_res = self.verifier.verify_action(action, pre_state, post_state, act_result)
            step.verification_passed = v_res.passed
            if v_res.passed:
                step.status = StepStatus.COMPLETED
                step_history.append({'step': step_num, 'action': action.action, 'result': act_result, 'verified': True})
            else:
                log.warning(f'Verification failed on step {step_num}: {v_res.reason}. Initiating recovery...')
                can_recover, alt_action, rec_msg = self.recovery.attempt_recovery(step, v_res)
                if can_recover and alt_action:
                    if progress_callback:
                        progress_callback(f'Recovering: {rec_msg}')
                    rec_ok, rec_res = self.executor.execute(alt_action)
                    time.sleep(0.4)
                    post_rec_state = self.observer.observe(force_fresh=True)
                    v_rec = self.verifier.verify_action(alt_action, pre_state, post_rec_state, rec_res)
                    if v_rec.passed:
                        step.status = StepStatus.RECOVERED
                        step.result = f'{act_result} -> Recovered: {rec_res}'
                        step.verification_passed = True
                    else:
                        step.status = StepStatus.FAILED
                        step.error = f'Recovery attempt failed: {v_rec.reason}'
                else:
                    step.status = StepStatus.FAILED
                    step.error = v_res.reason
            step.duration = time.time() - step_start
            audit.record_step(step)
            if step.status != StepStatus.FAILED:
                continue
            final_message = f'Step {step_num} ({action.action}) failed: {step.error}'
            break
        audit.finalize(status='COMPLETED' if is_completed else 'INCOMPLETE')
        audit_file = audit.save_to_file()
        summary = {'task_id': task_id, 'goal': goal, 'success': is_completed, 'message': final_message, 'steps_executed': len(audit.entries), 'duration': time.time() - start_time, 'audit_file': audit_file}
        safe_bridge_emit('agentTaskComplete', summary)
        return summary


_global_agent: Optional[ComputerUseAgent] = None

def get_computer_agent() -> ComputerUseAgent:
    global _global_agent
    if _global_agent is None:
        _global_agent = ComputerUseAgent()
    return _global_agent

