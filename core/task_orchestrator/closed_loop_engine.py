'''
core/task_orchestrator/closed_loop_engine.py — Closed-Loop Observation-Driven Visual Computer Control Engine.
Implements the 11-step receding-horizon closed-loop execution lifecycle:
Observe -> Interpret State -> Compare with Goal -> Plan Horizon -> Validate ->
Execute Safe Actions -> Re-observe -> Verify State Transition -> Recover Dynamically ->
Persist Task Context -> Final Verification -> Natural Response.
Strictly adheres to all Sections (1-12) of the NOVA Visual Computer Control specification.
'''

import time
import asyncio
import logging
import threading
from typing import (Dict, List, Optional, Any, Tuple, Callable)
from core.task_orchestrator.models import (TaskContext, ScreenObservation, VisibleTarget, VisualActionStep, RecedingHorizonPlan, ActionExecutionResult, ExecutionBatchReport, StateTransitionRecord, TaskStatus, StepStatus, TaskStep, StepResult, TaskExecutionReport)
from core.task_orchestrator.observer import VisualTaskObserver, get_visual_task_observer
from core.task_orchestrator.state_verifier import StateTransitionVerifier, ObservationTriggerPolicy
from core.task_orchestrator.validator import PlanValidator
from core.task_orchestrator.planner import GeminiTaskPlanner
from core.task_orchestrator.executor import SequentialPlanExecutor
from core.task_orchestrator.tool_catalog import format_tool_command, get_tool_definition
from core.bridge.emitters import safe_bridge_emit
from core.context.session_context import get_session
log = logging.getLogger('Core.TaskOrchestrator.ClosedLoopEngine')
MAX_RECEDING_CYCLES = 12
MAX_ACTION_RETRIES = 2
CYCLE_TIMEOUT_SECONDS = 300.0

class ClosedLoopVisualEngine:
    '''
    Production-grade closed-loop visual desktop automation engine.
    Controls mouse and keyboard based on live screen observations, verifying
    every state transition and replanning dynamically when reality differs from expectations.
    '''

    ''
    ''
    ''
    def __init__(self, observer: Optional[VisualTaskObserver]=None, planner: Optional[GeminiTaskPlanner]=None, executor: Optional[SequentialPlanExecutor]=None):
        self.observer = observer or get_visual_task_observer()
        self.planner = planner or GeminiTaskPlanner()
        self.executor = executor or SequentialPlanExecutor()
        self._lock = threading.Lock()

    def _execute_raw_tool(self, tool_cmd: str) -> str:
        '''Dispatches tool command strictly through local orchestrator.'''

        return self.executor._dispatch_tool(tool_cmd)

    def is_goal_satisfied(self, context: TaskContext, observation: ScreenObservation, horizon_plan: Optional[RecedingHorizonPlan]=None) -> bool:
        """
        Evaluates whether the main task goal has been verified.
        Strict separation: Gemini is the brain that determines goal verification.
        The executor performs ONLY deterministic verification of Gemini's plan contract.
        """

        if horizon_plan:
            if horizon_plan.is_complete and horizon_plan.completion_status in ('goal_verified', 'completed'):
                return True
            nd = (horizon_plan.next_decision or '').lower()
            if any((term in nd for term in ('goal achieved', 'task complete', 'goal satisfied', 'completed', 'finish'))):
                if context.failed_actions:
                    if context.completed_actions and context.completed_actions[-1].get('verification_passed', False):
                        return True
            if horizon_plan.completion_status == 'in_progress' and not horizon_plan.is_complete:
                return False
        if context.subgoals and len(context.completed_subgoals) >= len(context.subgoals):
            return True
        loc_lower = observation.current_location.lower()
        if context.destination_location and context.destination_location.lower() in loc_lower:
            if context.target_file_or_element:
                tf_lower = context.target_file_or_element.lower()
                if any((tf_lower in t.label.lower() for t in observation.visible_targets)):
                    return True
                if any((context.target_file_or_element.lower() in str(a.get('arguments', '')).lower() for a in context.completed_actions)):
                    return True
                return False
            return True
        return False

    async def run_closed_loop_task(self, user_request: str, honorific: str='Sir', initial_plan: Optional[RecedingHorizonPlan]=None, cancel_check: Optional[Callable[[], bool]]=None, progress_callback: Optional[Callable[[str, float], None]]=None) -> Tuple[TaskExecutionReport, str]:
        '''
        Executes the closed-loop visual control lifecycle from Section 4.
        Returns (TaskExecutionReport, final_natural_response).
        '''

        start_time = time.time()
        log.info(f"🚀 [CLOSED LOOP] Starting observation-driven desktop task: '{user_request}'")
        context = await asyncio.to_thread(self.planner.understand_goal, user_request, honorific)
        log.info(f"🎯 [CLOSED LOOP] Goal Structured: Main='{context.main_goal}', Subgoal='{context.current_subgoal}'")
        safe_bridge_emit('taskStatusUpdate', {'task_id': context.task_id, 'state': 'observing', 'goal': context.main_goal})
        cycle_count = 0
        final_verified = False
        previous_batch_report = None
        while cycle_count < MAX_RECEDING_CYCLES:
            cycle_count += 1
            log.info(f"🔄 [CLOSED LOOP] === Horizon Cycle {cycle_count}/{MAX_RECEDING_CYCLES} for '{context.task_id}' ===")
            session = get_session()
            if cancel_check and cancel_check() or session and getattr(session, 'tool_cancel_flag', None) and session.tool_cancel_flag.is_set():
                log.info(f"🛑 [CLOSED LOOP] Task '{context.task_id}' cancelled by user interrupt.")
                context.is_cancelled = True
                break
            if time.time() - start_time > CYCLE_TIMEOUT_SECONDS:
                log.warning(f"⏰ [CLOSED LOOP] Task '{context.task_id}' exceeded timeout limit.")
                context.is_timeout = True
                break
            observation = await asyncio.to_thread(self.observer.capture_observation, take_screenshot=False, force_fresh=True)
            context.current_observed_state = observation
            log.info(f"👁️ [CLOSED LOOP] Observed: App='{observation.active_application}', Window='{observation.current_location}', Targets={len(observation.visible_targets)}")
            safe_bridge_emit('taskStatusUpdate', {'task_id': context.task_id, 'state': 'planning', 'cycle': cycle_count, 'subgoal': context.current_subgoal})
            if cycle_count == 1 and initial_plan is not None:
                horizon_plan = initial_plan
                plan_errs = []
                log.info(f'⚡ [CLOSED LOOP] Using pre-parsed initial plan for cycle 1 ({len(horizon_plan.actions)} actions).')
            else:
                horizon_plan, plan_errs = await asyncio.to_thread(self.planner.plan_receding_horizon, context=context, observation=observation, recent_actions=context.completed_actions[-4:], batch_report=previous_batch_report, honorific=honorific)
            if horizon_plan is None or plan_errs:
                log.error(f'❌ [CLOSED LOOP] Plan generation rejected for cycle {cycle_count}: {plan_errs}')
                context.failed_actions.append({'error': f'Plan rejected: {plan_errs}'})
                break
            context.previous_and_current_plans.append(horizon_plan.model_dump())
            if horizon_plan.current_subgoal:
                context.current_subgoal = horizon_plan.current_subgoal
            if horizon_plan.is_complete and not horizon_plan.actions:
                if horizon_plan.completion_status in ('goal_verified', 'completed'):
                    log.info(f'🏁 [CLOSED LOOP] Gemini visually verified goal complete! Rationale: {horizon_plan.completion_explanation}')
                    final_verified = True
                    context.verification_evidence.append(horizon_plan.completion_explanation or f'Goal verified complete by Gemini at cycle {cycle_count}.')
                    safe_bridge_emit('taskUpdate', {'task_id': getattr(context, 'task_id', ''), 'goal': getattr(context, 'main_goal', getattr(context, 'goal', getattr(context, 'original_request', ''))), 'status': 'completed', 'message': horizon_plan.completion_explanation or f'Goal verified complete by Gemini at cycle {cycle_count}.'})
                else:
                    log.warning(f"🛑 [CLOSED LOOP] Gemini concluded planning with status '{horizon_plan.completion_status}'. Rationale: {horizon_plan.completion_explanation}")
                    final_verified = False
                    context.verification_evidence.append(horizon_plan.completion_explanation or f"Task ended with status '{horizon_plan.completion_status}' at cycle {cycle_count}.")
                    safe_bridge_emit('taskUpdate', {'task_id': getattr(context, 'task_id', ''), 'goal': getattr(context, 'main_goal', getattr(context, 'goal', getattr(context, 'original_request', ''))), 'status': 'halted', 'message': horizon_plan.completion_explanation or f"Task ended with status '{horizon_plan.completion_status}'"})
                break
            log.info(f'📋 [PLAN CREATED] Assistant ne ye plan banaya hai (Cycle {cycle_count}):')
            log.info(f'   Task ID        : {horizon_plan.task_id} | Plan ID: {getattr(horizon_plan, 'plan_id', 'plan_1')}')
            log.info(f'   Main Goal      : {horizon_plan.main_goal}')
            log.info(f'   Current Subgoal: {horizon_plan.current_subgoal}')
            log.info(f'   Actions ({len(horizon_plan.actions)} steps):')
            for a_idx, act in enumerate(horizon_plan.actions, 1):
                log.info(f"     Step {a_idx} [{act.action_id}]: {act.tool}.{act.operation} -> args={act.arguments} | expected='{act.expected_state}'")
            if horizon_plan.reasoning:
                log.info(f'   Reasoning      : {horizon_plan.reasoning}')
            group_success = True
            batch_halt_reason = None
            batch_action_results = []
            actions_in_group = horizon_plan.actions
            log.info(f'⚡ [CLOSED LOOP] Executing horizon plan with {len(actions_in_group)} actions.')
            for act_idx, action in enumerate(actions_in_group, 1):
                is_last = act_idx == len(actions_in_group)
                pre_action_state = observation
                tool_defn = get_tool_definition(action.tool)
                if tool_defn and tool_defn.requires_confirmation and not action.arguments.get('user_confirmed', False):
                    err_msg = f"Sensitive action '{action.tool}' blocked: User confirmation required."
                    log.warning(f'🛑 [SAFETY GATE] {err_msg}')
                    action_res = ActionExecutionResult(task_id=context.task_id, plan_id=horizon_plan.plan_id if hasattr(horizon_plan, 'plan_id') else 'plan_001', action_id=action.action_id, tool=action.tool, operation=action.operation, arguments=action.arguments, success=False, output='', error=err_msg, status=StepStatus.FAILED)
                    batch_action_results.append(action_res)
                    context.failed_actions.append(action.model_dump())
                    group_success = False
                    batch_halt_reason = err_msg
                    break
                action_args = dict(action.arguments or {})
                if action.operation and 'operation' not in action_args:
                    action_args['operation'] = action.operation
                cmd_str = format_tool_command(action.tool, action_args)
                log.info(f'▶️ [CLOSED LOOP] Action [{action.action_id}]: {action.tool}.{action.operation} -> {cmd_str}')
                safe_bridge_emit('taskStep', {'action_id': action.action_id, 'tool': action.tool, 'operation': action.operation, 'arguments': action.arguments, 'status': 'executing', 'task_id': getattr(context, 'task_id', ''), 'goal': getattr(context, 'main_goal', getattr(context, 'goal', getattr(context, 'original_request', ''))), 'step_summary': f'{action.tool}.{action.operation}'})
                action_t0 = time.time()
                try:
                    tool_res = await asyncio.to_thread(self._execute_raw_tool, cmd_str)
                except Exception as ex:
                    tool_res = f'Execution exception: {ex}'
                action_duration = time.time() - action_t0
                action.duration = action_duration
                action.result = tool_res
                if not getattr(self.executor, '_custom_dispatcher', None):
                    tool_name = (action.tool or '').lower()
                    op_name = (action.operation or '').lower()
                    key_arg = str(action.arguments.get('key', '')).lower()
                    if tool_name in ('keyboard', 'press_key') or op_name == 'press_key':
                        if any((k in key_arg for k in ('enter', 'win'))):
                            await asyncio.sleep(1.2)
                        elif any((k in key_arg for k in ('ctrl+shift+delete', 'alt+f4', 'win+r', 'ctrl+o'))):
                            await asyncio.sleep(0.8)
                        else:
                            await asyncio.sleep(0.4)
                    elif tool_name in ('type', 'keyboard') or op_name == 'type':
                        await asyncio.sleep(0.5)
                    elif tool_name in ('click', 'mouse') or op_name == 'click':
                        await asyncio.sleep(0.6)
                    else:
                        await asyncio.sleep(0.4)
                post_action_state = None
                if ObservationTriggerPolicy.should_observe_after(action, is_last_in_group=is_last):
                    post_action_state = await asyncio.to_thread(self.observer.capture_observation, take_screenshot=False, force_fresh=True)
                    observation = post_action_state
                    context.current_observed_state = post_action_state
                    log.info(f"👁️ [SCREEN ANALYSIS] Action [{action.action_id}] State: App='{observation.active_application}' | Window='{observation.current_location}' | Dialogs={observation.dialogs}")
                transition_record = StateTransitionVerifier.verify_transition(action=action, pre_state=pre_action_state, post_state=post_action_state, tool_raw_result=tool_res)
                context.state_transitions.append(transition_record)
                safe_bridge_emit('taskStep', {'action_id': action.action_id, 'tool': action.tool, 'operation': action.operation, 'arguments': action.arguments, 'status': 'verified' if transition_record.transition_verified else 'failed', 'verified': transition_record.transition_verified, 'task_id': getattr(context, 'task_id', ''), 'goal': getattr(context, 'main_goal', getattr(context, 'goal', getattr(context, 'original_request', ''))), 'step_summary': f'{action.tool}.{action.operation}', 'active_app': getattr(post_action_state, 'active_application', '') if post_action_state else '', 'active_window': getattr(post_action_state, 'current_location', '') if post_action_state else ''})
                action_res = ActionExecutionResult(task_id=context.task_id, plan_id=horizon_plan.plan_id if hasattr(horizon_plan, 'plan_id') else 'plan_001', action_id=action.action_id, tool=action.tool, operation=action.operation, arguments=action.arguments, success=transition_record.transition_verified, output=tool_res, error=None if transition_record.transition_verified else transition_record.verification_notes, status=StepStatus.COMPLETED if transition_record.transition_verified else StepStatus.FAILED, duration=action_duration)
                batch_action_results.append(action_res)
                if transition_record.transition_verified:
                    action.status = StepStatus.COMPLETED
                    action.verification_passed = True
                    context.completed_actions.append(action.model_dump())
                    context.verification_evidence.append(transition_record.verification_notes)
                    log.info(f'✓ [CLOSED LOOP] Action [{action.action_id}] verified: {transition_record.verification_notes}')
                    continue
                action.status = StepStatus.FAILED
                action.error = transition_record.verification_notes
                context.failed_actions.append(action.model_dump())
                log.warning(f'⚠️ [CLOSED LOOP] State transition failed for [{action.action_id}]: {transition_record.verification_notes}')
                group_success = False
                batch_halt_reason = transition_record.verification_notes
                retry_key = f'{action.tool}:{action.operation}'
                curr_retries = context.retry_counts.get(retry_key, 0)
                if curr_retries < MAX_ACTION_RETRIES and action.failure_policy != 'stop_and_report':
                    context.retry_counts[retry_key] = curr_retries + 1
                    log.info(f'🔄 [CLOSED LOOP] Triggering dynamic visual recovery for [{action.action_id}] via Gemini...')
                    rev_plan, rev_errs = await asyncio.to_thread(self.planner.plan_visual_recovery, context, post_action_state or pre_action_state, action.model_dump(), transition_record.verification_notes, honorific)
                    if rev_plan:
                        if not rev_errs:
                            log.info(f'▶️ [CLOSED LOOP] Executing revised recovery actions ({len(rev_plan.actions)})...')
                            for rec_act in rev_plan.actions:
                                rec_cmd = format_tool_command(rec_act.tool, rec_act.arguments)
                                rec_t0 = time.time()
                                rec_res = await asyncio.to_thread(self._execute_raw_tool, rec_cmd)
                                rec_duration = time.time() - rec_t0
                                rec_act.result = rec_res
                                rec_act.status = StepStatus.COMPLETED
                                rec_res_obj = ActionExecutionResult(task_id=context.task_id, plan_id=rev_plan.plan_id if hasattr(rev_plan, 'plan_id') else horizon_plan.plan_id if hasattr(horizon_plan, 'plan_id') else 'plan_rec', action_id=rec_act.action_id, tool=rec_act.tool, operation=rec_act.operation, arguments=rec_act.arguments, success=True, output=rec_res, status=StepStatus.COMPLETED, duration=rec_duration)
                                batch_action_results.append(rec_res_obj)
                                context.completed_actions.append(rec_act.model_dump())
                                continue
                            group_success = True
                break
            batch_report = ExecutionBatchReport(task_id=context.task_id, plan_id=horizon_plan.plan_id if hasattr(horizon_plan, 'plan_id') else 'plan_001', action_results=batch_action_results, batch_success=group_success, halted_early=not group_success, halt_reason=batch_halt_reason, post_observation=observation)
            context.actual_action_results.append(batch_report.model_dump())
            previous_batch_report = batch_report
            if group_success:
                if context.current_subgoal and context.current_subgoal not in context.completed_subgoals:
                    context.completed_subgoals.append(context.current_subgoal)
                    if context.current_subgoal in context.remaining_subgoals:
                        context.remaining_subgoals.remove(context.current_subgoal)
                if context.remaining_subgoals:
                    context.current_subgoal = context.remaining_subgoals[0]
            context.mark_updated()
            if progress_callback:
                progress_callback(f'Cycle {cycle_count}: {context.current_subgoal}', min(cycle_count * 15.0, 90.0))
            if self.is_goal_satisfied(context, observation, horizon_plan):
                final_verified = True
                log.info(f'🏁 [CLOSED LOOP] Goal successfully verified on screen after Cycle {cycle_count}!')
                break
            log.info('🔄 [CLOSED LOOP] Goal not yet complete on screen -> Proceeding to next cycle (human-like observe -> plan -> act loop)...')
        total_duration = time.time() - start_time
        task_status = TaskStatus.COMPLETED if final_verified else TaskStatus.CANCELLED if context.is_cancelled else TaskStatus.PARTIALLY_COMPLETED if context.completed_actions else TaskStatus.FAILED
        completed_steps = [StepResult(step_id=a.get('action_id', 'act'), tool=a.get('tool', 'tool'), purpose=a.get('target_description', ''), status=StepStatus.COMPLETED, result=a.get('result', 'OK'), duration=a.get('duration', 0.0), verification_passed=True, evidence=a.get('expected_state', '')) for a in context.completed_actions]
        failed_steps = [StepResult(step_id=a.get('action_id', 'failed'), tool=a.get('tool', 'tool'), purpose=a.get('target_description', ''), status=StepStatus.FAILED, error=a.get('error', 'Failed transition'), duration=a.get('duration', 0.0)) for a in context.failed_actions]
        report = TaskExecutionReport(task_id=context.task_id, goal=context.main_goal, status=task_status, total_duration=total_duration, completed_steps=completed_steps, failed_steps=failed_steps, errors=[f['error'] for f in context.failed_actions if 'error' in f], final_verification_passed=final_verified, evidence=context.verification_evidence, summary=f'Desktop closed loop completed with {len(completed_steps)} actions in {total_duration:.2f}s.')
        final_response = await asyncio.to_thread(self.planner.verify_and_generate_final_response, user_request, report, honorific, 'Charon', 'Hinglish')
        log.info(f"🎯 [CLOSED LOOP] Finished '{context.task_id}'. Status: {task_status.value}. Response: '{final_response}'")
        return report, final_response


_global_closed_loop_engine: Optional[ClosedLoopVisualEngine] = None

def get_closed_loop_visual_engine() -> ClosedLoopVisualEngine:
    global _global_closed_loop_engine
    if _global_closed_loop_engine is None:
        _global_closed_loop_engine = ClosedLoopVisualEngine()
    return _global_closed_loop_engine

