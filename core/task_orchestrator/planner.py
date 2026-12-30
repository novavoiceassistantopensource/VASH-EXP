'''
core/task_orchestrator/planner.py — Gemini Task Planning and Verification Client.
Coordinates Gemini structured output generation, bounded plan repair loops,
recovery replanning, and final verification response generation.
'''

import os
import json
import logging
from typing import (Dict, List, Optional, Any, Tuple)
from core.task_orchestrator.models import TaskPlan, TaskExecutionReport
from core.task_orchestrator.validator import PlanValidator, ValidationResult
from core.task_orchestrator.prompts import PromptManager
log = logging.getLogger('Core.TaskOrchestrator.Planner')
DEFAULT_MODEL = 'gemini-2.5-flash'
MAX_REPAIR_ATTEMPTS = 2

class GeminiTaskPlanner:
    '''
    Communicates with Google Gemini via the modern official google.genai SDK
    to generate structured execution plans, repair invalid plans, and formulate final verified responses.
    '''

    def __init__(self, api_key: Optional[str]=None, model_name: str=DEFAULT_MODEL):
        self.api_key = api_key or os.getenv('GOOGLE_API_KEY', '').strip()
        self.model_name = model_name or os.getenv('GEMINI_MODEL', DEFAULT_MODEL)
        self._client = None

    def _get_client(self):
        if self._client is None and self.api_key:
            try:
                from google import genai
                self._client = genai.Client(api_key=self.api_key)
            except Exception as e:
                log.warning(f'Failed to initialize google.genai client: {e}')
            return self._client
        return self._client

    def _call_gemini(self, prompt: str, enforce_json: bool=True) -> str:
        '''Invokes Gemini model synchronously with fallback models if quota is exhausted.'''

        client = self._get_client()
        if not client:
            raise RuntimeError('Google Gemini API client is not configured or missing GOOGLE_API_KEY.')
        from google.genai import types
        config = types.GenerateContentConfig(automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        if enforce_json:
            config.response_mime_type = 'application/json'
        models_to_try = [self.model_name]
        for fallback in ('gemini-2.5-flash-lite', 'gemini-2.0-flash', 'gemini-2.5-pro'):
            if fallback not in models_to_try:
                models_to_try.append(fallback)
        last_err = None
        for m in models_to_try:
            try:
                response = client.models.generate_content(model=m, contents=[prompt], config=config)
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                err_str = str(e)
                if '429' not in err_str:
                    if 'RESOURCE_EXHAUSTED' in err_str or 'quota' in err_str.lower():
                        log.warning(f"⚠️ [PLANNER] Model '{m}' hit quota limit (429). Falling back to next available model...")
                        last_err = e
                continue
        if last_err:
            raise last_err
        return ''

    def plan_task(self, user_request: str, honorific: str='Sir') -> Tuple[Optional[TaskPlan], List[str]]:
        '''
        Generates a complete structured execution plan for an actionable user request.
        Includes a bounded plan-repair loop if the initial plan fails deterministic validation.
        '''

        planner_prompt = PromptManager.get_planner_prompt(user_request, honorific=honorific)
        log.info(f"🧠 [PLANNER] Querying Gemini for execution plan: '{user_request}'")
        try:
            raw_response = self._call_gemini(planner_prompt, enforce_json=True)
        except Exception as e:
            log.error(f'Gemini planner call failed: {e}')
            return None, [f'Gemini API request failed: {e}']
        val_res = PlanValidator.validate_plan(raw_response)
        if val_res.is_valid:
            p = val_res.plan
            log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
            log.info(f'   Task ID    : {p.task_id} | Goal: {p.goal}')
            log.info(f'   Total Steps: {len(p.steps)}')
            for idx, step in enumerate(p.steps, 1):
                log.info(f"     Step {idx} [{step.step_id}]: {step.tool} -> args={step.arguments} | purpose='{step.purpose}'")
            return val_res.plan, []
        log.warning(f'⚠️ [PLANNER] Initial plan invalid ({len(val_res.errors)} errors). Entering repair loop...')
        current_invalid = raw_response
        current_errors = val_res.errors
        for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
            log.info(f'🔧 [PLANNER REPAIR] Repair attempt {attempt}/{MAX_REPAIR_ATTEMPTS}...')
            repair_prompt = PromptManager.get_plan_repair_prompt(user_request=user_request, invalid_plan_str=current_invalid, validation_errors=current_errors, honorific=honorific)
            try:
                repaired_response = self._call_gemini(repair_prompt, enforce_json=True)
            except Exception as e:
                log.error(f'Gemini plan repair call failed on attempt {attempt}: {e}')
            repaired_val = PlanValidator.validate_plan(repaired_response)
            if repaired_val.is_valid:
                p = repaired_val.plan
                log.info(f'✅ [PLANNER REPAIR] Plan repaired successfully on attempt {attempt}.')
                log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
                log.info(f'   Task ID    : {p.task_id} | Goal: {p.goal}')
                log.info(f'   Total Steps: {len(p.steps)}')
                for idx, step in enumerate(p.steps, 1):
                    log.info(f"     Step {idx} [{step.step_id}]: {step.tool} -> args={step.arguments} | purpose='{step.purpose}'")
                return repaired_val.plan, []
            current_invalid = repaired_response
            current_errors = repaired_val.errors
            continue
        log.error('❌ [PLANNER] Plan repair budget exhausted. Refusing to execute invalid plan.')
        return None, current_errors

    def plan_recovery(self, user_request: str, completed_steps: List[Dict[str, Any]], failed_steps: List[Dict[str, Any]], errors: List[str], honorific: str='Sir') -> Tuple[Optional[TaskPlan], List[str]]:
        '''
        Queries Gemini to generate a revised plan addressing the failure
        while strictly preserving completed steps.
        '''

        recovery_prompt = PromptManager.get_recovery_prompt(user_request=user_request, completed_steps=completed_steps, failed_steps=failed_steps, errors=errors, honorific=honorific)
        log.info('🔄 [RECOVERY PLANNER] Querying Gemini for revised plan...')
        try:
            raw_response = self._call_gemini(recovery_prompt, enforce_json=True)
        except Exception as e:
            log.error(f'Gemini recovery call failed: {e}')
            return None, [f'Gemini recovery request failed: {e}']
        val_res = PlanValidator.validate_plan(raw_response)
        if val_res.is_valid:
            log.info(f'✅ [RECOVERY PLANNER] Valid revised plan generated with {len(val_res.plan.steps)} steps.')
            return val_res.plan, []
        return None, val_res.errors

    def verify_and_generate_final_response(self, user_request: str, report: TaskExecutionReport, honorific: str='Sir', voice_name: str='Charon', language: str='Hinglish') -> str:
        '''
        Sends the consolidated execution report to Gemini to formulate an articulate,
        natural spoken final response reflecting verified execution evidence.
        '''

        report_text = report.to_readable_text()
        prompt = PromptManager.get_final_response_prompt(user_request=user_request, execution_report_text=report_text, honorific=honorific, voice_name=voice_name, language=language)
        log.info(f"🎙️ [VERIFIER] Querying Gemini for verified final response for task '{report.task_id}'...")
        try:
            spoken_text = self._call_gemini(prompt, enforce_json=False)
            if spoken_text:
                return spoken_text
        except Exception as e:
            log.error(f'Gemini final response query note: {e}')
        return self._deterministic_final_response(user_request, report, honorific)

    def _deterministic_final_response(self, user_request: str, report: TaskExecutionReport, honorific: str='Sir') -> str:
        '''Deterministic courteous fallback for final response generation without Gemini API.'''

        if report.status.value == 'completed':
            return f"Ji {honorific}, task '{user_request}' successfully complete ho gaya hai. Everything has been executed and verified as requested."
        if report.status.value == 'partially_completed':
            failed_str = f': {', '.join(report.errors)}' if report.errors else '.'
            return f"{honorific}, task '{user_request}' partially complete hua hai. Kuch steps execute ho gaye hain, lekin baaki steps me error aayi{failed_str}"
        err = report.errors[0] if report.errors else 'Operation could not complete.'
        return f'I apologize, {honorific}. Task execute karne me error aayi: {err}'

    def understand_goal(self, user_request: str, honorific: str='Sir') -> Any:
        '''
        Section 1: Converts actionable user request into a structured TaskContext.
        Universal parser capable of decomposing arbitrary computer tasks across applications.
        '''

        from core.task_orchestrator.models import TaskContext
        prompt = PromptManager.get_goal_understanding_prompt(user_request, honorific=honorific)
        try:
            raw_json = self._call_gemini(prompt, enforce_json=True)
            data = json.loads(raw_json)
            subgoals = data.get('subgoals', [])
            initial_subgoal = data.get('initial_subgoal') or (subgoals[0] if subgoals else f'Begin execution of {user_request}')
            if not subgoals:
                subgoals = [initial_subgoal]
            return TaskContext(original_request=user_request, main_goal=user_request, target_applications=data.get('target_applications', []), source_location=data.get('source_location'), destination_location=data.get('destination_location'), target_file_or_element=data.get('target_file_or_element'), required_outcome=data.get('required_outcome', f'Complete {user_request}'), completion_criteria=data.get('completion_criteria', [f'Verify outcome of {user_request}']), constraints_and_permissions=data.get('constraints_and_permissions', []), subgoals=subgoals, current_subgoal=initial_subgoal, remaining_subgoals=subgoals[1:] if len(subgoals) > 1 else [], completed_subgoals=[])
        except Exception as e:
            log.debug(f'Gemini goal understanding fallback to heuristic parser: {e}')
        main_goal = user_request
        req_lower = user_request.lower()
        known_apps = ['chrome', 'browser', 'edge', 'notepad', 'vs code', 'vscode', 'terminal', 'powershell', 'cmd', 'settings', 'calculator', 'calc', 'explorer', 'word', 'excel']
        app
        target_apps = None
        target_element = None
        for word in user_request.split():
            if '.' not in word:
                continue
            if not len(word) > 3:
                continue
            if word.endswith('.'):
                continue
            target_element = word.strip(' ,"\'')
            break
        subgoals = []
        if target_apps:
            subgoals.append(f'Launch or switch to {target_apps[0].title()}')
        else:
            subgoals.append(f'Prepare active workspace for {user_request}')
        subgoals.append(f'Perform core interactions for {user_request}')
        subgoals.append('Verify completed outcome on screen')
        return TaskContext(original_request=user_request, main_goal=main_goal, target_applications=target_apps, target_file_or_element=target_element, required_outcome=f'Successfully complete {user_request}', completion_criteria=[f"Final outcome of '{user_request}' verified on screen"], subgoals=subgoals, current_subgoal=subgoals[0], remaining_subgoals=subgoals[1:], completed_subgoals=[])

    def plan_receding_horizon(self, context: Any, observation: Any, recent_actions: Optional[List[Dict[str, Any]]]=None, batch_report: Optional[Any]=None, honorific: str='Sir') -> Tuple[Optional[Any], List[str]]:
        '''
        Generates next 1-3 immediate safe actions based on current observed screen state.
        Includes a bounded repair loop if Gemini returns an invalid plan.
        '''

        from core.task_orchestrator.models import RecedingHorizonPlan, VisualActionStep
        ctx_dict = context.model_dump() if hasattr(context, 'model_dump') else context
        obs_summary = observation.format_summary_for_planner() if hasattr(observation, 'format_summary_for_planner') else str(observation)
        prompt = PromptManager.get_visual_planner_prompt(context_dict=ctx_dict, observation_summary=obs_summary, recent_actions=recent_actions or [], batch_report=batch_report, honorific=honorific)
        log.info(f"🧠 [RECEDING-HORIZON PLANNER] Planning next actions for goal: '{context.main_goal}'")
        try:
            raw_response = self._call_gemini(prompt, enforce_json=True)
        except Exception as e:
            log.error(f'Gemini receding horizon planning failed: {e}')
            return None, [f'Planner API error: {e}']
        val_res = PlanValidator.validate_receding_horizon_plan(raw_response)
        if val_res.is_valid:
            p = val_res.plan
            log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
            log.info(f'   Task ID    : {p.task_id} (Plan ID: {getattr(p, 'plan_id', 'plan_1')})')
            log.info(f'   Main Goal  : {p.main_goal}')
            log.info(f'   Subgoal    : {p.current_subgoal}')
            log.info(f'   Is Complete: {p.is_complete} ({p.completion_status})')
            log.info(f'   Actions    : {len(p.actions)} step(s)')
            for idx, act in enumerate(p.actions, 1):
                log.info(f"     Step {idx} [{act.action_id}]: {act.tool}.{act.operation} -> args={act.arguments} | expected='{act.expected_state}'")
            if p.reasoning:
                log.info(f'   Reasoning  : {p.reasoning}')
            return val_res.plan, []
        log.warning(f'⚠️ [RECEDING-HORIZON PLANNER] Plan validation failed: {val_res.errors}. Entering bounded repair...')
        current_invalid = raw_response
        current_errors = val_res.errors
        for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
            log.info(f'🔧 [RECEDING-HORIZON REPAIR] Repair attempt {attempt}/{MAX_REPAIR_ATTEMPTS}...')
            errors_txt = '\n'.join((f'- {e}' for e in current_errors))
            repair_prompt = f"\n# ROLE: NOVA VISUAL PLAN REPAIR\nYour previous visual plan failed deterministic validation:\nValidation Errors:\n{errors_txt}\n\nPrevious Response:\n{current_invalid}\n\nRules:\n1. Fix all reported errors.\n2. Use ONLY the 3 permitted computer-interaction capabilities: Screen Analysis ('read_screen', 'take_screenshot'), Mouse Control ('mouse', 'click', 'scroll'), Keyboard Control ('keyboard', 'press_key', 'type').\n3. Output strictly valid raw JSON conforming to the RecedingHorizonPlan schema.\n".strip()
            try:
                repaired_response = self._call_gemini(repair_prompt, enforce_json=True)
                repaired_val = PlanValidator.validate_receding_horizon_plan(repaired_response)
                if repaired_val.is_valid:
                    p = repaired_val.plan
                    log.info(f'✅ [RECEDING-HORIZON REPAIR] Plan repaired on attempt {attempt}.')
                    log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
                    log.info(f'   Task ID    : {p.task_id} (Plan ID: {getattr(p, 'plan_id', 'plan_1')})')
                    log.info(f'   Main Goal  : {p.main_goal}')
                    log.info(f'   Subgoal    : {p.current_subgoal}')
                    log.info(f'   Is Complete: {p.is_complete} ({p.completion_status})')
                    log.info(f'   Actions    : {len(p.actions)} step(s)')
                    for idx, act in enumerate(p.actions, 1):
                        log.info(f"     Step {idx} [{act.action_id}]: {act.tool}.{act.operation} -> args={act.arguments} | expected='{act.expected_state}'")
                    return repaired_val.plan, []
            except Exception as e:
                log.error(f'Repair call failed on attempt {attempt}: {e}')
                return None, current_errors
            try:
                current_invalid = repaired_response
                current_errors = repaired_val.errors
            except Exception as e:
                log.error(f'Repair call failed on attempt {attempt}: {e}')
                return None, current_errors
            continue
        return None, current_errors

    def plan_visual_recovery(self, context: Any, observation: Any, failed_action: Dict[str, Any], failure_reason: str, honorific: str='Sir') -> Tuple[Optional[Any], List[str]]:
        '''
        Section 9: Dynamic Recovery. Generates revised local plan for current screen state.
        '''

        ctx_dict = context.model_dump() if hasattr(context, 'model_dump') else context
        obs_summary = observation.format_summary_for_planner() if hasattr(observation, 'format_summary_for_planner') else str(observation)
        prompt = PromptManager.get_visual_recovery_prompt(context_dict=ctx_dict, observation_summary=obs_summary, failed_action=failed_action, failure_reason=failure_reason, honorific=honorific)
        log.info(f"🔄 [VISUAL RECOVERY PLANNER] Planning recovery for goal: '{context.main_goal}' (Reason: {failure_reason})")
        try:
            raw_response = self._call_gemini(prompt, enforce_json=True)
            val_res = PlanValidator.validate_receding_horizon_plan(raw_response)
            if val_res.is_valid:
                return val_res.plan, []
            return None, val_res.errors
        except Exception as e:
            log.error(f'Gemini visual recovery call failed: {e}')
            return None, [f'Recovery planner error: {e}']


# WARNING: Decompyle incomplete
