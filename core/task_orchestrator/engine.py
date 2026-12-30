'''
core/task_orchestrator/engine.py — Master Task Orchestration Engine.
Coordinates the end-to-end lifecycle: Intent Recognition -> Gemini Planning ->
Plan Validation -> Sequential Tool Execution -> Dynamic Recovery -> Result Verification ->
Gemini Final Response.
'''

import re
import time
import asyncio
import logging
import threading
from typing import (Dict, List, Optional, Any, Tuple)
from core.task_orchestrator.models import (TaskPlan, TaskStep, TaskStatus, StepStatus, TaskExecutionReport)
from core.task_orchestrator.validator import PlanValidator, ValidationResult
from core.task_orchestrator.executor import SequentialPlanExecutor
from core.task_orchestrator.planner import GeminiTaskPlanner
from core.task_orchestrator.recovery import RecoveryManager, FailureClassifier
from core.task_orchestrator.prompts import PromptManager
from core.bridge.emitters import safe_bridge_emit
from core.context.session_context import get_session
from core.task_orchestrator.closed_loop_engine import ClosedLoopVisualEngine, get_closed_loop_visual_engine
log = logging.getLogger('Core.TaskOrchestrator.Engine')

class TaskOrchestrationEngine:
    '''
    Master Production Orchestrator managing execution plans and sequential tool operations.
    Prevents Gemini from directly executing tools, ensuring determinism, safety,
    observability, and factual verification.
    '''

    ''
    ''
    ''
    ''
    def __init__(self, planner: Optional[GeminiTaskPlanner]=None, executor: Optional[SequentialPlanExecutor]=None, recovery_mgr: Optional[RecoveryManager]=None, closed_loop: Optional[ClosedLoopVisualEngine]=None):
        self.planner = planner or GeminiTaskPlanner()
        self.executor = executor or SequentialPlanExecutor()
        self.recovery_mgr = recovery_mgr or RecoveryManager()
        self.closed_loop = closed_loop or ClosedLoopVisualEngine(planner=self.planner, executor=self.executor)
        self.active_tasks = {}
        self.task_history = []
        self._lock = threading.Lock()

    @staticmethod
    def is_computer_use_task(user_text: str) -> bool:
        '''
        Determines whether a task requires observation-driven closed-loop computer control.
        Universal classifier: detects any request to operate applications, GUI windows,
        browsers, documents, settings, dev tools, mouse, keyboard, screen analysis, or files.
        '''

        text = (user_text or '').strip().lower()
        if not text:
            return False
        if not TaskOrchestrationEngine.is_actionable_request(text):
            return False
        interactive_actions = ['click', 'double click', 'right click', 'type', 'press', 'key', 'hotkey', 'scroll', 'drag', 'select', 'navigate', 'browse', 'search', 'enter', 'copy', 'paste', 'cut', 'fill', 'edit', 'save', 'open', 'launch', 'switch', 'close', 'minimize', 'maximize', 'window', 'tab', 'menu', 'move', 'delete', 'write', 'find', 'screen analysis', 'read screen', 'take screenshot', 'folder', 'file', 'banao', 'likho', 'kholo', 'clear', 'remove', 'hatao', 'mitao', 'clean', 'report', 'analysis', 'analyze', 'check', 'bhejo', 'send', 'message', 'hello', 'hi', 'खोलो', 'खोल', 'भेजो', 'भेज', 'चलाओ', 'लिखो', 'सर्च', 'दिखाओ', 'करो', 'जाओ', 'काम करो', 'मैसेज', 'हेलो']
        app_or_interface = ['chrome', 'browser', 'google', 'website', 'url', 'web', 'youtube', 'notepad', 'document', 'editor', 'text', 'file', 'folder', 'explorer', 'vscode', 'vs code', 'code', 'terminal', 'powershell', 'cmd', 'settings', 'display', 'wifi', 'bluetooth', 'calculator', 'calc', 'desktop', 'dialog', 'button', 'screen', 'downloads', 'documents', 'history', 'cache', 'cookies', 'data', 'tab', 'page', 'site', 'whatsapp', 'whats app', 'whats-app', 'व्हाट्सएप', 'व्हाट्स ऐप', 'वाट्सएप', 'क्रोम', 'नोटपैड', 'यूट्यूब', 'कैलकुलेटर']
        has_action = any((act in text for act in interactive_actions))
        has_target = any((tgt in text for tgt in app_or_interface))
        return has_action or has_target

    is_visual_desktop_task = is_computer_use_task
    @staticmethod
    def is_actionable_request(user_text: str) -> bool:
        '''
        Determines whether a user request requires tool planning and execution,
        or is purely conversational chit-chat / live multimodal screen perception.
        '''

        text = (user_text or '').strip().lower()
        if not text:
            return False
        conversational_phrases = ['hi', 'hello', 'hey', 'good morning', 'good evening', 'good afternoon', 'how are you', 'kaise ho', 'kya haal hai', 'who are you', 'kaun ho tum', 'what is your name', 'tell me a joke', 'thank you', 'thanks', 'dhanyawad', 'shukriya']
        words = text.split()
        if len(words) <= 3:
            if any((text.startswith(p + ' ') for p in conversational_phrases if text == p)):
                return False
        vision_perception_phrases = ['screen analysis', 'meri screen dekho', 'screen dekho', 'screen pe dekho', 'screen par dekho', 'screen check', 'screen check karo', 'check my screen', 'look at my screen', 'see my screen', 'what is on my screen', "what's on my screen", 'screen par kya', 'screen pe kya', 'kya likha hai', 'kya likha h', 'kya likha', 'kya sentence hai', 'sentence likha', 'text likha', 'mistake', 'mistakes', 'galti', 'galtiyan', 'error dekho', 'error kya hai', 'dekho screen', 'dekho maine screen', 'dekho maine', 'dekho screen par', 'dekho screen pe', 'screen padho', 'screen read', 'read screen', 'read the text', 'read the sentence', 'proofread', 'स्क्रीन देखो', 'स्क्रीन पर देखो', 'स्क्रीन पर', 'स्क्रीन में', 'स्क्रीन चेक', 'क्या लिखा है', 'गलती', 'गलतियां', 'मिस्टेक', 'मिस्टेक्स']
        if any((vp in text for vp in vision_perception_phrases)):
            action_overrides = ['take screenshot', 'screenshot', 'screen short', 'save', 'open', 'kholo', 'copy', 'cut', 'paste', 'delete', 'click', 'dabao', 'type karo', 'likho', 'close', 'band', 'theek karo', 'fix karo', 'edit karo', 'खोलो', 'भेजो', 'लिखो', 'हटाओ', 'डिलीट', 'क्लिक', 'ठीक करो', 'एडिट करो']
            if not any((ao in text for ao in action_overrides)):
                return False
        action_keywords = ['screenshot', 'screen short', 'desktop', 'kholo', 'open', 'launch', 'start', 'run', 'close', 'band karo', 'minimize', 'maximize', 'tile', 'align', 'volume', 'sound', 'awaz', 'mute', 'unmute', 'brightness', 'lock', 'shutdown', 'restart', 'sleep', 'email', 'gmail', 'inbox', 'whatsapp', 'whats app', 'whats-app', 'message', 'bhejo', 'send', 'search', 'google', 'youtube', 'spotify', 'gana', 'play', 'pause', 'music', 'reminder', 'remind me', 'yaad dilana', 'schedule', 'notepad', 'write', 'likho', 'pdf', 'virus scan', 'scan', 'process', 'kill', 'task', 'folder', 'file', 'copy', 'paste', 'cut', 'delete', 'hatao', 'banao', 'create', 'make', 'click', 'dabao', 'press', 'type', 'scroll', 'move', 'downloads', 'documents', 'browser', 'chrome', 'edge', 'code', 'terminal', 'cmd', 'error solve', 'check karo', 'history', 'clear', 'report', 'analysis', 'analyze', 'clean', 'mitao', 'काम करो', 'एक काम करो', 'जाओ', 'खोलो', 'खोल', 'खोलिए', 'भेजो', 'भेज', 'भेजिए', 'चलाओ', 'लिखो', 'सर्च', 'ढूंढो', 'दिखाओ', 'करो', 'मैसेज', 'व्हाट्सएप', 'व्हाट्स ऐप', 'वाट्सएप', 'क्रोम', 'नोटपैड', 'यूट्यूब']
        return any((k in text for k in action_keywords))

    async def execute_task(self, user_request: str, honorific: str='Sir', voice_name: str='Charon', language: str='Hinglish', pre_parsed_plan: Optional[TaskPlan]=None) -> Tuple[TaskExecutionReport, str]:
        '''
        Executes the mandatory core workflow:
        User Request -> Gemini Planning -> Plan Validation -> Sequential Tool Execution ->
        Dynamic Recovery (if needed) -> Result Verification -> Gemini Final Response.

        Returns (execution_report, final_natural_response).
        '''

        start_time = time.time()
        log.info(f"🚀 [TASK ENGINE] Initiating actionable task workflow for: '{user_request}'")
        if pre_parsed_plan is None:
            if self.is_visual_desktop_task(user_request):
                log.info(f"👁️ [TASK ENGINE] Routing to Closed-Loop Visual Execution Engine: '{user_request}'")
                return await self.closed_loop.run_closed_loop_task(user_request=user_request, honorific=honorific)
        plan = pre_parsed_plan
        plan_errors = []
        if plan is None:
            safe_bridge_emit('taskStatusUpdate', {'state': 'planning', 'goal': user_request})
            plan, plan_errors = await asyncio.to_thread(self.planner.plan_task, user_request, honorific)
        if plan is None or plan_errors:
            log.error(f"❌ [TASK ENGINE] Unable to generate a valid plan for: '{user_request}'. Errors: {plan_errors}")
            err_msg = plan_errors[0] if plan_errors else 'Could not generate a valid execution plan.'
            failed_report = TaskExecutionReport(task_id='failed_plan', goal=user_request, status=TaskStatus.FAILED, total_duration=time.time() - start_time, errors=[err_msg], summary=f'Plan generation rejected: {err_msg}')
            final_resp = f'I apologize, {honorific}. Main is task ke liye safe execution plan create nahi kar paya: {err_msg}'
            return failed_report, final_resp
        with self._lock:
            self.active_tasks[plan.task_id] = plan
        safe_bridge_emit('taskStatusUpdate', {'task_id': plan.task_id, 'state': 'ready', 'goal': plan.goal, 'steps_count': len(plan.steps)})
        report = await self.executor.execute_plan(plan)
        if report.status in (TaskStatus.PARTIALLY_COMPLETED, TaskStatus.FAILED) and report.failed_steps:
            failed_step = report.failed_steps[0]
            category = FailureClassifier.classify(failed_step.error or '', failed_step.tool)
            if FailureClassifier.is_recoverable(category) and self.recovery_mgr.can_attempt_recovery(plan.task_id):
                attempt_num = self.recovery_mgr.record_recovery_attempt(plan.task_id)
                log.info(f"🔄 [TASK ENGINE] Triggering dynamic recovery (Attempt {attempt_num}) for task '{plan.task_id}'...")
                safe_bridge_emit('taskStatusUpdate', {'task_id': plan.task_id, 'state': 'recovering', 'recovery_attempt': attempt_num})
                completed_dicts = [s.model_dump() for s in report.completed_steps]
                failed_dicts = [s.model_dump() for s in report.failed_steps]
                revised_plan, rec_errors = await asyncio.to_thread(self.planner.plan_recovery, user_request, completed_dicts, failed_dicts, report.errors, honorific)
                if revised_plan:
                    if not rec_errors:
                        log.info(f'▶️ [TASK ENGINE] Executing revised recovery plan ({len(revised_plan.steps)} steps)...')
                        revised_report = await self.executor.execute_plan(revised_plan)
                        all_completed = report.completed_steps + revised_report.completed_steps
                        unique_completed = {s.step_id: s for s in all_completed}
                        report.completed_steps = list(unique_completed.values())
                        report.failed_steps = revised_report.failed_steps
                        report.skipped_steps = revised_report.skipped_steps
                        report.status = revised_report.status
                        report.total_duration += revised_report.total_duration
                        report.evidence.extend(revised_report.evidence)
        safe_bridge_emit('taskStatusUpdate', {'task_id': plan.task_id, 'state': 'verifying', 'execution_status': report.status.value})
        final_response = await asyncio.to_thread(self.planner.verify_and_generate_final_response, user_request, report, honorific, voice_name, language)
        with self._lock:
            self.active_tasks.pop(plan.task_id, None)
            self.task_history.append(report)
        log.info(f"🎯 [TASK ENGINE] Workflow complete. Final Response: '{final_response}'")
        return report, final_response


_global_engine: Optional[TaskOrchestrationEngine] = None
_engine_lock = threading.Lock()

def get_task_orchestration_engine() -> TaskOrchestrationEngine:
    global _global_engine
    with _engine_lock:
        if _global_engine is None:
            _global_engine = TaskOrchestrationEngine()
        return _global_engine

