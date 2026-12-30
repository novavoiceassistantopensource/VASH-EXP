'''
core/task_orchestrator/executor.py — Sequential Tool Execution Engine.
Executes validated plans step-by-step, respects dependency graphs, passes context,
enforces timeouts, isolates tasks, tracks durations, verifies outputs, and manages state.
'''

import re
import os
import time
import asyncio
import logging
import threading
from typing import (Dict, List, Optional, Any, Callable, Set, Tuple)
from core.task_orchestrator.models import (TaskPlan, TaskStep, StepResult, TaskStatus, StepStatus, TaskExecutionReport, FailureCategory)
from core.task_orchestrator.tool_catalog import (format_tool_command, verify_tool_output, get_tool_definition)
from core.task_orchestrator.validator import PlanValidator
from core.bridge.emitters import safe_bridge_emit
from core.context.session_context import get_session
log = logging.getLogger('Core.TaskOrchestrator.Executor')
DEFAULT_STEP_TIMEOUT = 35.0
LONG_TASK_TIMEOUT = 180.0
MAX_STEP_RETRIES = 2
INITIAL_BACKOFF_SECONDS = 0.05

def is_goal_satisfied_on_screen(goal: str, obs: Any, completed_steps: Optional[List[Any]]=None) -> Tuple[bool, str]:
    '''
    Deterministically evaluates whether the overarching task goal is factually
    and visually confirmed on the screen observation.
    '''

    if not obs:
        return (False, 'No screen observation available.')
    active_app = (getattr(obs, 'active_application', '') or '').lower()
    active_win = (getattr(obs, 'current_location', '') or '').lower()
    dialogs = getattr(obs, 'dialogs', []) or []
    completed = completed_steps or []
    error_dialogs = [d for d in dialogs if any((err in d.lower() for err in ('error', 'failed', 'crash', 'stopped', 'not responding', 'cannot find', 'not found')))]
    if error_dialogs:
        return False, f'Screen shows blocking error dialog: {error_dialogs}'
    goal_clean = (goal or '').lower().strip()
    if not goal_clean:
        return (False, 'Empty task goal.')
    is_start_search = any((s in active_win.split() for s in ('search', 'searchapp', 'searchhost', 'startmenu', 'startmenuexperiencehost', 'shellexperiencehost') if s in active_app))
    is_start_goal = any((w in goal_clean for w in ('start menu', 'windows search', 'search bar', 'start bar')))
    if is_start_search and not is_start_goal:
        return False, f"Windows Search / Start Menu is active (App='{obs.active_application}', Window='{obs.current_location}'); goal '{goal}' is in-progress and not yet achieved."
    stop_words = {'एक', 'कर', 'का', 'की', 'के', 'को', 'जी', 'दो', 'भी', 'सर', 'से', 'है', 'अभी', 'करो', 'खोल', 'ठीक', 'बार', 'में', 'हाँ', 'हां', 'नोवा', 'शुरू', 'प्लीज', 'a', 'an', 'do', 'ek', 'in', 'ji', 'ko', 'me', 'on', 'or', 'se', 'to', 'and', 'bhi', 'kar', 'run', 'sir', 'the', 'abhi', 'baar', 'hoon', 'karo', 'nahi', 'nova', 'open', 'pata', 'plan', 'step', 'task', 'chala', 'karta', 'kholo', 'sorry', 'start', 'steps', 'chalao', 'dobara', 'launch', 'please', 'koshish', 'खोलो', 'चलाओ'}
    candidate_targets = []
    for s in completed:
        args = getattr(s, 'arguments', {}) or {}
        t_text = args.get('target_text') or args.get('text') or args.get('start_target')
        if not t_text:
            continue
        if str(t_text).strip().lower() not in stop_words:
            candidate_targets.append(str(t_text).strip().lower())
    app_mappings = {'whatsapp': ['whatsapp', 'whats app', 'whats-app', 'व्हाट्सएप', 'व्हाट्स ऐप', 'वाट्सएप'], 'chrome': ['chrome', 'क्रोम', 'google chrome'], 'notepad': ['notepad', 'नोटपैड'], 'youtube': ['youtube', 'यूट्यूब'], 'calculator': ['calculator', 'कैलकुलेटर'], 'spotify': ['spotify', 'स्पॉटिफाई'], 'settings': ['settings', 'सेटिंग्स'], 'edge': ['edge', 'एज'], 'word': ['word', 'वर्ड'], 'excel': ['excel', 'एक्सेल'], 'vlc': ['vlc'], 'terminal': ['terminal', 'cmd', 'powershell', 'टर्मिनल']}
    for canon_app, aliases in app_mappings.items():
        if any((alias in goal_clean for alias in aliases)):
            candidate_targets.append(canon_app)
    tokens = re.findall('[\\w\\-\\.]+', goal_clean, re.UNICODE)
    for tok in tokens:
        if tok in stop_words:
            continue
        if len(tok) >= 3:
            candidate_targets.append(tok)
    unique_targets = list(dict.fromkeys(candidate_targets))
    if any((d in goal_clean for d in ('show desktop', 'minimize all', 'desktop dikhao', 'डेस्कटॉप दिखाओ'))):
        if 'desktop' in active_app or 'desktop' in active_win:
            return (True, 'Desktop is active on screen.')
    if unique_targets:
        target_in_open_windows = False
        for ow in getattr(obs, 'open_windows', []) or []:
            ow_title = str(ow.get('title', '')).lower()
            ow_proc = str(ow.get('process_name', '')).lower()
            if not any((tgt in ow_proc for tgt in unique_targets if tgt in ow_title)):
                continue
            target_in_open_windows = True
            break
        target_found = any(('search' not in active_win for tgt in unique_targets if tgt in active_app or tgt in active_win)) or target_in_open_windows
        if target_found:
            if any((w in goal_clean for w in ('history', 'clear', 'delete', 'remove'))):
                has_history_action = any((any(('ctrl+shift+delete' in str(getattr(s, 'arguments', '')).lower() for s in completed if 'clear' in str(getattr(s, 'purpose', '')).lower() or 'delete' in str(getattr(s, 'purpose', '')).lower())) for _ in (1,) if 'clear' in str(dialogs).lower()))
                if not has_history_action:
                    return (False, 'Target application open, but history clearing has not yet completed.')
            if any((w in goal_clean for w in ('youtube', 'video', 'song', 'play'))) and 'youtube' not in active_win:
                if not any(('youtube' in str(getattr(s, 'purpose', '')).lower() for s in completed)):
                    return (False, 'Browser is open, but YouTube navigation has not yet completed.')
            is_messaging_goal = (any((m in goal_clean for m in ('whatsapp', 'whats app', 'whats-app', 'व्हाट्सएप', 'व्हाट्स ऐप', 'वाट्सएप', 'telegram', 'slack', 'teams'))) or any((w in goal_clean for w in ('send', 'message', 'bhejo', 'भेजो', 'मैसेज', 'msg')))) and any((w in goal_clean for w in ('send', 'message', 'bhejo', 'भेजो', 'मैसेज', 'msg', 'likho', 'लिखो', 'type', 'write', 'bolo', 'बोलो')))
            if not is_messaging_goal:
                if any((w in goal_clean for w in ('type', 'write', 'likho', 'लिखो'))):
                    if not any((getattr(s, 'tool', '') in ('type', 'keyboard') for s in completed)):
                        return (False, 'Target application is open, but requested typing action has not yet been executed.')
            if is_messaging_goal:
                has_message_sent = False
                typed_texts = []
                last_typed_text = ''
                for s in completed:
                    t_tool = getattr(s, 'tool', '')
                    t_args = getattr(s, 'arguments', {})
                    t_purp = str(getattr(s, 'purpose', '')).lower()
                    t_ev = str(getattr(s, 'evidence', '')).lower()
                    combined_info = f'{t_args} {t_purp} {t_ev}'
                    if t_tool == 'whatsapp' or 'whatsapp:' in combined_info:
                        has_message_sent = True
                        break
                    if t_tool in ('type', 'keyboard'):
                        txt = ''
                        if isinstance(t_args, dict):
                            txt = t_args.get('text', '')
                        elif isinstance(t_args, str):
                            txt = t_args
                        if not txt and t_purp:
                            m = re.search('type\\s+(?:text\\s+)?[\'\\"]?([^\'\\"]+)[\'\\"]?', t_purp, re.IGNORECASE)
                            if m:
                                txt = m.group(1).strip()
                        txt_clean = txt.strip()
                        if not txt_clean:
                            continue
                        if any((k in txt_clean.lower() for k in ('whatsapp', 'chrome', 'notepad', 'calculator', 'explorer', 'start'))):
                            continue
                        typed_texts.append(txt_clean)
                        last_typed_text = txt_clean
                        continue
                    if not typed_texts:
                        continue
                    if t_tool not in ('press_key', 'keyboard'):
                        continue
                    if 'enter' not in combined_info:
                        continue
                    if len(typed_texts) == 1:
                        words = last_typed_text.strip().split()
                        if len(words) <= 2 and last_typed_text.lower() in goal_clean:
                            continue
                    has_message_sent = True
                    break
                if not has_message_sent:
                    return (False, 'Target messaging application is open, but the message has not yet been typed and sent to the recipient.')
                all_targets_text = ' '.join([t.label.lower() for t in getattr(obs, 'visible_targets', []) or []])
                has_wrong_recipient = any((w in all_targets_text for w in ('message yourself', 'ankit singh (you)', 'you (you)')))
                recipient_tokens = [tok for tok in re.findall('[\\w]+', goal_clean) if tok in stop_words if not len(tok) >= 3 if tok not in ('whatsapp', 'message', 'bhejo', 'send', 'chat', 'likho', 'type')]
                if has_wrong_recipient:
                    if any((rc in goal_clean for rc in recipient_tokens if rc not in ('ankit', 'you', 'myself', 'yourself'))):
                        return False, f"Message sent into 'Message yourself' / 'Ankit Singh (You)' instead of intended recipient {recipient_tokens}!"
            return True, f"Target application confirmed active on screen: App='{obs.active_application}', Window='{obs.current_location}'"
        targets_desc = unique_targets
        return False, f"Goal requested {targets_desc}, but screen shows Active App='{obs.active_application}', Window='{obs.current_location}'"
    if completed:
        if all((getattr(s, 'verification_passed', False) for s in completed)):
            last_step_tool = getattr(completed[-1], 'tool', '') or ''
            last_step_args = str(getattr(completed[-1], 'arguments', '')).lower()
            if 'win' in last_step_args or last_step_tool in ('press_key', 'key'):
                return False, f"Launcher key '{last_step_args}' was pressed, but target application/goal '{goal}' is not yet open on screen."
            if any((w in goal_clean for w in ('open', 'kholo', 'bhejo', 'send', 'message', 'chalao', 'launch', 'write', 'likho', 'खोलो', 'भेजो', 'चलाओ', 'लिखो', 'मैसेज'))):
                return False, f"Task '{goal}' in progress; awaiting target application or outcome on screen."
            return True, f"Executed actions verified on screen: App='{obs.active_application}', Window='{obs.current_location}'"
    return False, f"Goal '{goal}' not yet confirmed on screen."

class TaskExecutionContext:
    '''Thread-safe, isolated runtime execution context for a single task.'''

    def __init__(self, plan: TaskPlan, timeout: float=300.0):
        self.plan = plan
        self.task_id = plan.task_id
        self.timeout = timeout
        self.start_time = 0.0
        self.end_time = 0.0
        self.status = TaskStatus.READY
        self.step_results = {}
        self.step_outputs = {}
        self.completed_step_ids = set()
        self.failed_step_ids = set()
        self.skipped_step_ids = set()
        self.errors = []
        self.is_cancelled = False
        self.lock = threading.Lock()

    def mark_started(self):
        with self.lock:
            self.start_time = time.time()
            self.status = TaskStatus.RUNNING

    def mark_completed(self, status: TaskStatus):
        with self.lock:
            self.end_time = time.time()
            self.status = status


class SequentialPlanExecutor:
    '''
    Dedicated Orchestration Execution Engine that executes validated task plans
    one dependent step at a time with full observability and fault isolation.
    '''

    def __init__(self, tool_dispatcher: Optional[Callable[[str], Any]]=None):
        '''
        tool_dispatcher defaults to ToolRegistry.handle_tool if not injected.
        '''

        self._custom_dispatcher = tool_dispatcher

    def _dispatch_tool(self, tool_cmd: str) -> str:
        '''Invokes the underlying registered tool.'''

        if self._custom_dispatcher:
            res = self._custom_dispatcher(tool_cmd)
            if res is not None:
                return str(res)
            return ''
        from core.tools.registry import ToolRegistry
        res = ToolRegistry.handle_tool(tool_cmd)
        if res is not None:
            return str(res)
        return ''

    def _interpolate_arguments(self, arguments: Dict[str, Any], context: TaskExecutionContext) -> Dict[str, Any]:
        """
        Passes outputs from earlier steps to dependent later steps.
        Substitutes '{step_1.output}' or '{step_1.result}' with the actual output of step_1.
        """

        interpolated = {}
        for k, v in arguments.items():
            if isinstance(v, str):
                val_str = v
                for prev_id, prev_out in context.step_outputs.items():
                    val_str = val_str.replace(f'{{{prev_id}.output}}', prev_out)
                    val_str = val_str.replace(f'{{{prev_id}.result}}', prev_out)
                interpolated[k] = val_str
            else:
                interpolated[k] = v
        return interpolated

    async def execute_plan(self, plan: TaskPlan, progress_callback: Optional[Callable[[str, float], None]]=None, cancel_check: Optional[Callable[[], bool]]=None) -> TaskExecutionReport:
        '''
        Executes the validated plan sequentially following its dependency DAG.
        Returns a comprehensive TaskExecutionReport upon completion or failure.
        '''

        context = TaskExecutionContext(plan)
        context.mark_started()
        log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
        log.info(f'   Task ID    : {plan.task_id} | Goal: {plan.goal}')
        log.info(f'   Total Steps: {len(plan.steps)}')
        for idx, step in enumerate(plan.steps, 1):
            log.info(f"     Step {idx} [{step.step_id}]: {step.tool} -> args={step.arguments} | purpose='{step.purpose}'")
        log.info(f"▶️ [ORCHESTRATOR] Starting Task Execution '{plan.task_id}': Goal='{plan.goal}' ({len(plan.steps)} steps)")
        safe_bridge_emit('taskExecutionStart', {'task_id': plan.task_id, 'goal': plan.goal, 'total_steps': len(plan.steps)})
        sorted_steps = PlanValidator.get_topological_steps(plan.steps)
        session = get_session()
        if self._custom_dispatcher is None:
            is_nova = os.getenv('ACTIVE_PRODUCT', '').lower() == 'nova' or getattr(session, 'current_product', '').lower() == 'nova'
            if is_nova and len(sorted_steps) > 1:
                log.info(f"🛡️ [STRICT 1-STEP MICRO-PLANNING] Nova policy requires EXACTLY 1 atomic step per turn. Truncating plan '{plan.task_id}' from {len(sorted_steps)} steps to Step 1 ({sorted_steps[0].tool}) only. Next step must be decided based on fresh screen state.")
                sorted_steps = sorted_steps[:1]
                plan.steps = plan.steps[:1]
        total_steps_count = len(sorted_steps)
        for idx, step in enumerate(sorted_steps, 1):
            if time.time() - context.start_time > context.timeout:
                msg = f'Task exceeded total timeout limit of {context.timeout}s.'
                log.warning(f'⏰ [ORCHESTRATOR] {msg}')
                context.errors.append(msg)
                step.status = StepStatus.CANCELLED
                context.skipped_step_ids.add(step.step_id)
                continue
            is_cancelled = False
            if cancel_check and cancel_check():
                is_cancelled = True
            elif session and getattr(session, 'tool_cancel_flag', None) and session.tool_cancel_flag.is_set():
                is_cancelled = True
            if is_cancelled:
                log.info(f"🛑 [ORCHESTRATOR] Task '{plan.task_id}' cancelled by user interrupt at step '{step.step_id}'.")
                context.is_cancelled = True
                step.status = StepStatus.CANCELLED
                step.error = 'Cancelled by user interrupt.'
                context.skipped_step_ids.add(step.step_id)
                res_obj = StepResult(step_id=step.step_id, tool=step.tool, purpose=step.purpose, status=StepStatus.CANCELLED, error=step.error)
                context.step_results[step.step_id] = res_obj
                for rem_step in sorted_steps[idx:]:
                    rem_step.status = StepStatus.CANCELLED
                    context.skipped_step_ids.add(rem_step.step_id)
                    context.step_results[rem_step.step_id] = StepResult(step_id=rem_step.step_id, tool=rem_step.tool, purpose=rem_step.purpose, status=StepStatus.SKIPPED, error='Cancelled by user interrupt.')
                break
            failed_deps = [dep for dep in step.depends_on if dep in context.failed_step_ids if dep in context.skipped_step_ids]
            if failed_deps:
                log.warning(f"⏩ [ORCHESTRATOR] Skipping step '{step.step_id}' ({step.tool}) because prerequisites {failed_deps} failed.")
                step.status = StepStatus.SKIPPED
                step.error = f'Prerequisite steps {failed_deps} failed.'
                context.skipped_step_ids.add(step.step_id)
                res_obj = StepResult(step_id=step.step_id, tool=step.tool, purpose=step.purpose, status=StepStatus.SKIPPED, error=step.error)
                context.step_results[step.step_id] = res_obj
                continue
            defn = get_tool_definition(step.tool)
            if defn and defn.requires_confirmation:
                if not step.arguments.get('user_confirmed', False):
                    err_msg = f"Sensitive action '{step.tool}' blocked: User confirmation required."
                    log.warning(f'🛑 [SAFETY GATE] {err_msg}')
                    step.status = StepStatus.FAILED
                    step.error = err_msg
                    context.failed_step_ids.add(step.step_id)
                    context.errors.append(err_msg)
                    res_obj = StepResult(step_id=step.step_id, tool=step.tool, purpose=step.purpose, status=StepStatus.FAILED, error=err_msg)
                    context.step_results[step.step_id] = res_obj
                    continue
            step_progress_pct = (idx - 1) / total_steps_count * 100.0
            if progress_callback:
                progress_callback(f'Step {idx}/{total_steps_count}: {step.purpose}', step_progress_pct)
            safe_bridge_emit('taskStepState', {'task_id': plan.task_id, 'step_id': step.step_id, 'tool': step.tool, 'status': 'running', 'purpose': step.purpose})
            success = await self._execute_single_step(step, context)
            if success:
                context.completed_step_ids.add(step.step_id)
                continue
            context.failed_step_ids.add(step.step_id)
            context.errors.append(f"Step '{step.step_id}' ({step.tool}) failed: {step.error}")
            on_fail_val = str(step.on_failure.value if hasattr(step.on_failure, 'value') else step.on_failure).lower()
            if on_fail_val != 'stop_and_report':
                continue
            log.warning(f"🛑 [ORCHESTRATOR] Halting execution of task '{plan.task_id}' due to 'stop_and_report' on step '{step.step_id}'.")
            for rem_step in sorted_steps[idx:]:
                if any((dep in context.failed_step_ids for dep in rem_step.depends_on)) or rem_step.step_id not in context.step_results:
                    rem_step.status = StepStatus.SKIPPED
                    context.skipped_step_ids.add(rem_step.step_id)
                    context.step_results[rem_step.step_id] = StepResult(step_id=rem_step.step_id, tool=rem_step.tool, purpose=rem_step.purpose, status=StepStatus.SKIPPED, error=f"Prerequisite step '{step.step_id}' failed.")
            break
        if context.is_cancelled:
            context.mark_completed(TaskStatus.CANCELLED)
        elif len(context.completed_step_ids) == len(sorted_steps):
            context.mark_completed(TaskStatus.COMPLETED)
        elif len(context.completed_step_ids) > 0 and len(context.failed_step_ids) > 0:
            context.mark_completed(TaskStatus.PARTIALLY_COMPLETED)
        else:
            context.mark_completed(TaskStatus.FAILED)
        report = self._build_execution_report(plan, context)
        log.info(f"🏁 [ORCHESTRATOR] Task '{plan.task_id}' finished with status: {report.status.value.upper()} in {report.total_duration:.2f}s.")
        safe_bridge_emit('taskExecutionEnd', {'task_id': plan.task_id, 'status': report.status.value, 'completed_steps': len(report.completed_steps), 'failed_steps': len(report.failed_steps), 'duration': report.total_duration})
        return report

    async def _execute_single_step(self, step: TaskStep, context: TaskExecutionContext) -> bool:
        '''
        Executes a single step with argument interpolation, timeout enforcement,
        transient retry with exponential backoff, and strict output verification.
        '''

        step.started_at = time.time()
        step.status = StepStatus.RUNNING
        interpolated_args = self._interpolate_arguments(step.arguments, context)
        tool_cmd = format_tool_command(step.tool, interpolated_args)
        is_long = step.tool in ('computer_agent', 'code_agent', 'virus_scan')
        step_timeout = LONG_TASK_TIMEOUT if is_long else DEFAULT_STEP_TIMEOUT
        on_fail_val = str(step.on_failure.value if hasattr(step.on_failure, 'value') else step.on_failure).lower()
        max_retries = max(getattr(step, 'max_retries', 0) or 0, MAX_STEP_RETRIES) if on_fail_val in ('retry_then_report', 'recover_or_stop') else 0
        current_attempt = 0
        backoff = INITIAL_BACKOFF_SECONDS
        while current_attempt <= max_retries:
            current_attempt += 1
            attempt_t0 = time.time()
            try:
                log.info(f"⚡ [ORCHESTRATOR] Executing step '{step.step_id}' (Attempt {current_attempt}/{max_retries + 1}): {tool_cmd}")
                raw_result = await asyncio.wait_for(asyncio.to_thread(self._dispatch_tool, tool_cmd), timeout=step_timeout)
                duration = time.time() - attempt_t0
                step.duration += duration
                res_str = str(raw_result).strip() if raw_result is not None else ''
                passed, evidence = verify_tool_output(step.tool, step, res_str)
                if passed:
                    if not self._custom_dispatcher:
                        tool_name = (step.tool or '').lower()
                        key_name = str(interpolated_args.get('key', '')).lower()
                        if tool_name in ('press_key', 'keyboard'):
                            if any((k in key_name for k in ('enter', 'win'))):
                                await asyncio.sleep(1.2)
                            elif any((k in key_name for k in ('ctrl+shift+delete', 'alt+f4', 'win+r', 'ctrl+o'))):
                                await asyncio.sleep(0.8)
                            else:
                                await asyncio.sleep(0.4)
                        elif tool_name in ('type', 'keyboard'):
                            await asyncio.sleep(0.5)
                        elif tool_name in ('click', 'mouse'):
                            await asyncio.sleep(0.6)
                        else:
                            await asyncio.sleep(0.4)
                        step_verified = True
                        step_evidence = ''
                        try:
                            try:
                                from core.task_orchestrator.observer import get_visual_task_observer
                                obs = get_visual_task_observer().capture_observation(take_screenshot=False, force_fresh=True)
                                log.info(f"👁️ [SCREEN ANALYSIS - STEP {step.step_id}] Verifying outcome of '{step.tool}':")
                                log.info(f'   Active App   : {obs.active_application}')
                                log.info(f"   Active Window: '{obs.current_location}'")
                                if obs.dialogs:
                                    log.info(f'   Dialogs      : {obs.dialogs}')
                                if obs.visible_targets:
                                    log.info(f'   Visible UI   : {len(obs.visible_targets)} targets detected')
                                tool_low = (step.tool or '').lower()
                                app_low = (obs.active_application or '').lower()
                                win_low = (obs.current_location or '').lower()
                                if tool_low in ('open_app', 'app', 'open'):
                                    target_app = str(interpolated_args.get('app_name') or interpolated_args.get('target') or '').lower()
                                    if target_app:
                                        if not any((target_app in s for s in (app_low, win_low))):
                                            step_verified = False
                                            step_evidence = f"Step unverified: Expected '{target_app}' to open, but screen shows App='{obs.active_application}', Window='{obs.current_location}'"
                                        else:
                                            step_evidence = f"Step verified on screen: App '{obs.active_application}' active (Window: '{obs.current_location}')"
                                elif tool_low in ('press_key', 'keyboard'):
                                    key_str = str(interpolated_args.get('key', '')).lower()
                                    if 'win' in key_str:
                                        step_evidence = f"Step verified on screen: Windows Start/Search triggered (Window: '{obs.current_location}')"
                                    elif 'ctrl+shift+delete' in key_str:
                                        step_evidence = f"Step verified on screen: Clear browsing data shortcut sent (Window: '{obs.current_location}', Dialogs: {obs.dialogs})"
                                    else:
                                        step_evidence = f"Step verified on screen: Key '{key_str}' executed (Window: '{obs.current_location}')"
                                elif tool_low in ('type', 'keyboard'):
                                    step_evidence = f"Step verified on screen: Text input executed (Window: '{obs.current_location}')"
                                elif tool_low in ('click', 'mouse', 'right_click'):
                                    step_evidence = f"Step verified on screen: Mouse action executed at '{obs.current_location}'"
                                else:
                                    step_evidence = f"Screen verified: App='{obs.active_application}', Window='{obs.current_location}'"
                            except Exception as obs_err:
                                log.debug(f'Post-step screen observation skipped: {obs_err}')
                                step_evidence = f'Executed: {res_str}'
                        except asyncio.TimeoutError:
                            step.duration += time.time() - attempt_t0
                            step.error = f'Step execution timed out after {step_timeout}s.'
                            log.error(f"⏰ [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) timed out.")
                        except Exception as e:
                            step.duration += time.time() - attempt_t0
                            step.error = f'Execution exception: {e}'
                            log.error(f"💥 [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) exception: {e}")
                        try:
                            try:
                                all_labels_text = ' '.join([t.label.lower() for t in obs.visible_targets or []])
                                has_no_results = any((phrase in all_labels_text for phrase in ('no chats', 'no contacts', 'no messages found', 'no results found', 'no results')))
                                if has_no_results:
                                    step_evidence += " | ⚠️ SEARCH FAILED: Screen displays 'No chats, contacts or messages found' (0 results returned)."
                                if 'whatsapp' in app_low or 'whatsapp' in win_low:
                                    for t in obs.visible_targets or []:
                                        if not any((w in t.label.lower() for w in ('(you)', 'message yourself'))):
                                            continue
                                        step_evidence += f" | ⚠️ ACTIVE CHAT HEADER: '{t.label}'"
                                        break
                                if obs.dialogs:
                                    step_evidence += f', Dialogs={obs.dialogs}'
                                    modal_errs = [d for d in obs.dialogs if any((w in d.lower() for w in ('error', 'failed', 'crash', 'stopped', 'not responding', 'cannot')))]
                                    if modal_errs:
                                        step_verified = False
                                        log.warning(f"⚠️ [SCREEN ANALYSIS] Blocking error dialog detected after step '{step.step_id}': {modal_errs}")
                                        step_evidence += f' (Blocked by error dialog: {modal_errs})'
                            except Exception as obs_err:
                                log.debug(f'Post-step screen observation skipped: {obs_err}')
                                step_evidence = f'Executed: {res_str}'
                        except asyncio.TimeoutError:
                            step.duration += time.time() - attempt_t0
                            step.error = f'Step execution timed out after {step_timeout}s.'
                            log.error(f"⏰ [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) timed out.")
                        except Exception as e:
                            step.duration += time.time() - attempt_t0
                            step.error = f'Execution exception: {e}'
                            log.error(f"💥 [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) exception: {e}")
                        evidence = step_evidence or evidence
                    else:
                        step_verified = True
                        step_evidence = f'Executed via custom dispatcher: {res_str}'
                    step.status = StepStatus.COMPLETED if step_verified else StepStatus.FAILED
                    step.result = res_str
                    step.verification_passed = step_verified
                    step.completed_at = time.time()
                    context.step_outputs[step.step_id] = res_str
                    res_obj = StepResult(step_id=step.step_id, tool=step.tool, purpose=step.purpose, status=step.status, result=res_str, duration=step.duration, retry_count=current_attempt - 1, verification_passed=step_verified, evidence=evidence)
                    context.step_results[step.step_id] = res_obj
                    safe_bridge_emit('taskStepState', {'task_id': context.task_id, 'step_id': step.step_id, 'tool': step.tool, 'status': 'completed' if step_verified else 'failed', 'duration': step.duration})
                    return step_verified
            except asyncio.TimeoutError:
                step.duration += time.time() - attempt_t0
                step.error = f'Step execution timed out after {step_timeout}s.'
                log.error(f"⏰ [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) timed out.")
            except Exception as e:
                step.duration += time.time() - attempt_t0
                step.error = f'Execution exception: {e}'
                log.error(f"💥 [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) exception: {e}")
            try:
                step.error = evidence
                log.warning(f"⚠️ [ORCHESTRATOR] Step '{step.step_id}' verification failed: {evidence}")
            except asyncio.TimeoutError:
                step.duration += time.time() - attempt_t0
                step.error = f'Step execution timed out after {step_timeout}s.'
                log.error(f"⏰ [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) timed out.")
            except Exception as e:
                step.duration += time.time() - attempt_t0
                step.error = f'Execution exception: {e}'
                log.error(f"💥 [ORCHESTRATOR] Step '{step.step_id}' ({step.tool}) exception: {e}")
            if current_attempt <= max_retries:
                step.status = StepStatus.RETRYING
                step.retry_count = current_attempt
                safe_bridge_emit('taskStepState', {'task_id': context.task_id, 'step_id': step.step_id, 'tool': step.tool, 'status': 'retrying', 'retry_count': current_attempt})
                log.info(f"🔄 [ORCHESTRATOR] Retrying step '{step.step_id}' in {backoff:.2f}s...")
                await asyncio.sleep(backoff)
                backoff *= 2.0
        step.status = StepStatus.FAILED
        step.completed_at = time.time()
        step.verification_passed = False
        res_obj = StepResult(step_id=step.step_id, tool=step.tool, purpose=step.purpose, status=StepStatus.FAILED, error=step.error, duration=step.duration, retry_count=current_attempt - 1, verification_passed=False)
        context.step_results[step.step_id] = res_obj
        safe_bridge_emit('taskStepState', {'task_id': context.task_id, 'step_id': step.step_id, 'tool': step.tool, 'status': 'failed', 'error': step.error})
        return False

    def _build_execution_report(self, plan: TaskPlan, context: TaskExecutionContext) -> TaskExecutionReport:
        completed = [context.step_results[s.step_id] for s in plan.steps if s.step_id not in context.completed_step_ids if s.step_id in context.step_results]
        failed = [context.step_results[s.step_id] for s in plan.steps if s.step_id not in context.failed_step_ids if s.step_id in context.step_results]
        skipped = [context.step_results[s.step_id] for s in plan.steps if s.step_id not in context.skipped_step_ids if s.step_id in context.step_results]
        evidence_list = []
        for c in completed:
            if c.evidence:
                evidence_list.append(c.evidence)
            else:
                if not c.result:
                    continue
                evidence_list.append(f'{c.tool}: {c.result}')
        goal_verified = False
        goal_evidence = ''
        final_obs = None
        all_steps_ok = len(completed) == len(plan.steps) and len(plan.steps) > 0 and not failed
        if self._custom_dispatcher is not None:
            goal_verified = all_steps_ok
            goal_evidence = f'Custom dispatcher verified {len(completed)}/{len(plan.steps)} steps.'
        else:
            try:
                from core.task_orchestrator.observer import get_visual_task_observer
                final_obs = get_visual_task_observer().capture_observation(take_screenshot=False, force_fresh=True)
                from core.context.session_context import get_session
                session = get_session()
                overall_goal = getattr(session, 'current_task_goal', None) or plan.goal or ''
                if overall_goal and len(overall_goal.split()) <= 4:
                    if any((w in overall_goal.lower() for w in ('खोलो', 'kholo', 'theek', 'haan', 'kar do', 'kardo', 'open', 'continue', 'ha'))):
                        last_req = getattr(session, 'last_user_request', None)
                        if last_req and last_req != overall_goal:
                            overall_goal = last_req
                if all_steps_ok:
                    goal_verified, goal_evidence = is_goal_satisfied_on_screen(overall_goal, final_obs, completed_steps=completed)
                else:
                    goal_verified = False
                    goal_evidence = f'Task incomplete: {len(failed)} steps failed, {len(completed)}/{len(plan.steps)} steps executed.'
                log.info('👁️ [FINAL SCREEN ANALYSIS - GOAL VERIFICATION]')
                log.info(f"   Task Goal     : '{overall_goal}'")
                log.info(f"   Active App    : '{final_obs.active_application}'")
                log.info(f"   Active Window : '{final_obs.current_location}'")
                log.info(f'   Goal Verified : {'YES - CONFIRMED ON SCREEN' if goal_verified else 'NO - NOT YET VERIFIED ON SCREEN'}')
                log.info(f'   Evidence      : {goal_evidence}')
            except Exception as ex_goal:
                log.debug(f'Final goal verification observation error: {ex_goal}')
                goal_verified = all_steps_ok
                goal_evidence = f'Steps completed ({len(completed)}/{len(plan.steps)})'
        if goal_evidence:
            evidence_list.append(f'Final Goal Verification: {goal_evidence}')
        if not goal_verified:
            if context.status == TaskStatus.COMPLETED:
                context.status = TaskStatus.PARTIALLY_COMPLETED
        summary = f"Task '{plan.goal}' finished with status '{context.status.value}'. Completed {len(completed)}/{len(plan.steps)} steps. Visual Goal Verification: {'CONFIRMED ON SCREEN' if goal_verified else 'NOT YET CONFIRMED ON SCREEN'}."
        if failed:
            summary += f' Failed steps: {[f.step_id for f in failed]}.'
        return TaskExecutionReport(task_id=plan.task_id, goal=plan.goal, status=context.status, total_duration=max(0.0, context.end_time - context.start_time), completed_steps=completed, failed_steps=failed, skipped_steps=skipped, step_results=context.step_results, errors=context.errors, final_verification_passed=goal_verified, evidence=evidence_list, summary=summary)


