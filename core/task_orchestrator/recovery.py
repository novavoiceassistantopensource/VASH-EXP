'''
core/task_orchestrator/recovery.py — Dynamic Recovery and Failure Handling.
Categorizes failures, checks recoverability, prevents repeated irreversible actions,
and manages bounded plan revision cycles.
'''

import logging
from typing import (Dict, List, Optional, Any, Tuple)
from core.task_orchestrator.models import (TaskPlan, TaskStep, FailureCategory, TaskStatus, StepStatus, TaskExecutionReport)
log = logging.getLogger('Core.TaskOrchestrator.Recovery')
MAX_RECOVERY_ATTEMPTS = 2

class FailureClassifier:
    '''Classifies execution failures into precise failure categories.'''

    @classmethod
    def classify(cls, error_msg: str, tool_name: str) -> FailureCategory:
        if not error_msg:
            return FailureCategory.UNKNOWN
        low_err = error_msg.lower()
        if any((w in low_err for w in ('timeout', 'timed out', 'deadline exceeded'))):
            return FailureCategory.TIMEOUT
        if any((w in low_err for w in ('permission denied', 'unauthorized', 'confirmation required', 'safety gate'))):
            return FailureCategory.PERMISSION_DENIED
        if any((w in low_err for w in ('unknown tool', 'unsupported', 'not available'))):
            return FailureCategory.UNSUPPORTED
        if any((w in low_err for w in ('missing argument', 'invalid argument', 'required parameter', 'missing required'))):
            return FailureCategory.INVALID_ARGUMENT
        if any((w in low_err for w in ('prerequisite', 'not found', 'window nahi mili', 'no such file', 'app nahi mili'))):
            return FailureCategory.MISSING_PREREQUISITE
        if any((w in low_err for w in ('connection reset', 'network', 'temporary', 'busy', 'retry'))):
            return FailureCategory.TRANSIENT
        return FailureCategory.UNKNOWN

    @classmethod
    def is_recoverable(cls, category: FailureCategory) -> bool:
        '''Determines if a failure category can be dynamically recovered via replanning.'''

        if category in (FailureCategory.PERMISSION_DENIED, FailureCategory.UNSUPPORTED):
            return False
        return True


class RecoveryManager:
    '''
    Coordinates dynamic task recovery without repeating completed or irreversible actions.
    Enforces a strict bounded recovery budget.
    '''

    def __init__(self, max_recoveries: int=MAX_RECOVERY_ATTEMPTS):
        self.max_recoveries = max_recoveries
        self.recovery_attempts = {}

    def can_attempt_recovery(self, task_id: str) -> bool:
        current = self.recovery_attempts.get(task_id, 0)
        return current < self.max_recoveries

    def record_recovery_attempt(self, task_id: str) -> int:
        current = self.recovery_attempts.get(task_id, 0) + 1
        self.recovery_attempts[task_id] = current
        return current

    def build_recovery_context(self, original_goal: str, original_plan: TaskPlan, report: TaskExecutionReport) -> Dict[str, Any]:
        '''
        Builds clear recovery context preserving successfully completed steps
        and identifying the remaining unaccomplished goal.
        '''

        completed = []
        for s in report.completed_steps:
            completed.append({'step_id': s.step_id, 'tool': s.tool, 'purpose': s.purpose, 'result': s.result})
        failed = []
        for s in report.failed_steps:
            failed.append({'step_id': s.step_id, 'tool': s.tool, 'purpose': s.purpose, 'error': s.error})
        return {'original_goal': original_goal, 'completed_steps': completed, 'failed_steps': failed, 'errors': report.errors, 'instruction': "Generate a revised plan ONLY for the remaining goal. DO NOT repeat successfully completed irreversible actions (such as sending an email or launching an already running app). Use alternative registered tools or corrected parameters to achieve the user's original objective."}


