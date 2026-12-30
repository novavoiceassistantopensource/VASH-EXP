'''
core/agent/audit.py — Structured audit log and execution tracing for the Computer-Use Agent.
'''

import os
import json
import time
import logging
from typing import (Dict, List, Optional, Any)
from dataclasses import (dataclass, field, asdict)
from core.agent.schema import ActionStep
log = logging.getLogger('Core.Agent.Audit')

@dataclass
class AuditEntry:
    step_id: int
    action: str
    target: Optional[Dict[str, Any]]
    params: Dict[str, Any]
    result: Optional[str]
    verification_passed: bool
    status: str
    error: Optional[str]
    recovery_attempts: int
    duration: float
    timestamp: float = field(default_factory=time.time)

class TaskAuditLogger:
    '''Maintains execution traces for debugging, metrics, and transparency.'''

    def __init__(self, task_id: str, goal: str):
        self.task_id = task_id
        self.goal = goal
        self.start_time = time.time()
        self.end_time = None
        self.entries = []
        self.final_status = 'IN_PROGRESS'

    def record_step(self, step: ActionStep):
        safe_params = dict(step.action.params)
        for k in list(safe_params.keys()):
            if any((s in k.lower() for s in ('password', 'key', 'token', 'secret'))):
                safe_params[k] = '********'
        entry = AuditEntry(step_id=step.step_id, action=step.action.action, target=step.action.target.to_dict() if step.action.target else None, params=safe_params, result=step.result, verification_passed=step.verification_passed, status=step.status.value, error=step.error, recovery_attempts=step.recovery_attempts, duration=step.duration)
        self.entries.append(entry)

    def finalize(self, status: str='COMPLETED'):
        self.end_time = time.time()
        self.final_status = status

    def to_dict(self) -> Dict[str, Any]:
        return {'task_id': self.task_id, 'goal': self.goal, 'start_time': self.start_time, 'end_time': self.end_time, 'total_duration': (self.end_time or time.time()) - self.start_time, 'status': self.final_status, 'steps_count': len(self.entries), 'trace': [asdict(e) for e in self.entries]}

    def save_to_file(self, directory: Optional[str]=None) -> str:
        '''Saves JSON execution trace to audit directory.'''

        from core.config import get_user_data_dir
        audit_dir = directory or str(get_user_data_dir('VASH') / 'audit')
        os.makedirs(audit_dir, exist_ok=True)
        file_path = os.path.join(audit_dir, f'audit_{self.task_id}.json')
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(self.to_dict(), f, indent=2)
            log.info(f'Audit log saved: {file_path}')
        except Exception as e:
            log.warning(f'Failed to save audit log: {e}')
            return ''
        return file_path


