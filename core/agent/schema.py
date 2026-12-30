'''
core/agent/schema.py — Structured Action, Target, and Plan definitions for the Computer-Use Agent.
'''

from enum import Enum
import time
from typing import (Dict, List, Optional, Any, Union)
from pydantic import BaseModel, Field

class RiskLevel(str, Enum):
    LOW = 'LOW'
    MEDIUM = 'MEDIUM'
    HIGH = 'HIGH'
    CRITICAL = 'CRITICAL'

class TargetType(str, Enum):
    UI_ELEMENT = 'ui_element'
    COORDINATES = 'coordinates'
    WINDOW = 'window'
    APP = 'app'
    FILE = 'file'
    URL = 'url'
    TEXT = 'text'
    NONE = 'none'

class Target(BaseModel):
    '''Specification of the target of an action.'''

    type: TargetType = TargetType.NONE
    name: Optional[str] = None
    x: Optional[int] = None
    y: Optional[int] = None
    description: Optional[str] = None
    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)


class Action(BaseModel):
    '''Structured, validated action definition emitted by planner.'''

    action: str
    target: Optional[Target] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel = RiskLevel.LOW
    requires_confirmation: bool = False
    confirmation_prompt: Optional[str] = None
    expected_outcome: Optional[str] = None
    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class StepStatus(str, Enum):
    PENDING = 'PENDING'
    EXECUTING = 'EXECUTING'
    VERIFYING = 'VERIFYING'
    COMPLETED = 'COMPLETED'
    FAILED = 'FAILED'
    RECOVERED = 'RECOVERED'
    CANCELLED = 'CANCELLED'

class ActionStep(BaseModel):
    '''A single execution step in a planned subtask sequence.'''

    step_id: int
    action: Action
    status: StepStatus = StepStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    verification_passed: bool = False
    recovery_attempts: int = 0
    duration: float = 0.0
    timestamp: float = Field(default_factory=time.time)

class ActionPlan(BaseModel):
    '''Comprehensive plan generated for a natural language goal.'''

    plan_id: str
    goal: str
    steps: List[ActionStep] = Field(default_factory=list)
    current_step_index: int = 0
    max_steps: int = 20
    is_complete: bool = False
    created_at: float = Field(default_factory=time.time)
    def get_current_step(self) -> Optional[ActionStep]:
        if 0 <= self.current_step_index < len(self.steps):
            return self.steps[self.current_step_index]


