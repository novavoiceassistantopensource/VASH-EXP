'''
core/agent — Autonomous Computer-Use Agent with Planning, Execution, Verification, Recovery, and Safety.
'''

from core.agent.schema import (Action, Target, ActionStep, ActionPlan, RiskLevel, TargetType, StepStatus)
from core.agent.registry import ActionRegistry, ActionDefinition
from core.agent.planner import AgentPlanner
from core.agent.executor import ActionExecutor
from core.agent.verifier import (StateVerifier, VerificationResult, FailureType)
from core.agent.recovery import RecoveryEngine
from core.agent.safety import SafetyPolicy
from core.agent.audit import TaskAuditLogger
from core.agent.task_manager import ComputerUseAgent, get_computer_agent
__all__ = ['Action', 'Target', 'ActionStep', 'ActionPlan', 'RiskLevel', 'TargetType', 'StepStatus', 'ActionRegistry', 'ActionDefinition', 'AgentPlanner', 'ActionExecutor', 'StateVerifier', 'VerificationResult', 'FailureType', 'RecoveryEngine', 'SafetyPolicy', 'TaskAuditLogger', 'ComputerUseAgent', 'get_computer_agent']
