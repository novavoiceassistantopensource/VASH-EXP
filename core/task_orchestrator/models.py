'''
core/task_orchestrator/models.py — Data Contracts and Schemas for Task Planning and Orchestration.
Defines strict Pydantic models for plans, steps, status, execution reports, and recovery.
'''

from enum import Enum
import time
import uuid
from typing import (Dict, List, Optional, Any, Union)
from pydantic import (BaseModel, Field, model_validator)

class TaskStatus(str, Enum):
    '''Task-level execution lifecycle states.'''

    PLANNED = 'planned'
    PLANNING = 'planning'
    VALIDATING = 'validating'
    READY = 'ready'
    RUNNING = 'running'
    RETRYING = 'retrying'
    RECOVERING = 'recovering'
    VERIFYING = 'verifying'
    COMPLETED = 'completed'
    PARTIALLY_COMPLETED = 'partially_completed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'

class StepStatus(str, Enum):
    '''Step-level execution lifecycle states.'''

    PENDING = 'pending'
    RUNNING = 'running'
    RETRYING = 'retrying'
    VERIFYING = 'verifying'
    COMPLETED = 'completed'
    FAILED = 'failed'
    SKIPPED = 'skipped'
    CANCELLED = 'cancelled'

class FailureHandling(str, Enum):
    '''Failure handling strategies declared per step.'''

    STOP_AND_REPORT = 'stop_and_report'
    RETRY_THEN_REPORT = 'retry_then_report'
    RECOVER_OR_STOP = 'recover_or_stop'

class FailureCategory(str, Enum):
    '''Categorized tool execution failure types.'''

    TRANSIENT = 'transient'
    INVALID_ARGUMENT = 'invalid_argument'
    MISSING_PREREQUISITE = 'missing_prerequisite'
    PERMISSION_DENIED = 'permission_denied'
    UNSUPPORTED = 'unsupported'
    TIMEOUT = 'timeout'
    UNKNOWN = 'unknown'

class RiskLevel(str, Enum):
    '''Safety risk levels for tools and actions.'''

    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'
    CRITICAL = 'critical'

class TaskStep(BaseModel):
    '''
    A single planned tool step within an execution plan.
    Strictly specifies tool name, arguments, dependencies, expected result, and failure handling.
    '''

    step_id: str = Field(description="Unique identifier for this step, e.g., 'step_1', 'step_2'")
    tool: str = Field(description='Exact registered tool name from the whitelist')
    arguments: Dict[str, Any] = Field(default_factory=dict, description='Tool-specific input arguments')
    depends_on: List[str] = Field(default_factory=list, description='List of step_ids that must complete before this step')
    purpose: str = Field(default='', description='Clear explanation of why this step is required')
    expected_result: str = Field(default='', description='Expected immediate result of this tool execution')
    success_criteria: List[str] = Field(default_factory=list, description='Verifiable conditions confirming successful execution')
    on_failure: str = Field(default='stop_and_report', description='Strategy on failure: stop_and_report, retry_then_report, recover_or_stop')
    status: StepStatus = StepStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    duration: float = 0.0
    retry_count: int = 0
    verification_passed: bool = False
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    @model_validator(mode='before')
    @classmethod
    def normalize_on_failure(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if 'step_id' not in data or not data.get('step_id'):
                for k in ('action_id', 'id', 'step', 'stepId', 'actionId', 'name'):
                    if k not in data:
                        continue
                    if data[k] is None:
                        continue
                    data['step_id'] = str(data[k])
                    break
                if 'step_id' not in data or not data.get('step_id'):
                    data['step_id'] = 'step_1'
            elif isinstance(data['step_id'], int):
                data['step_id'] = f'step_{data['step_id']}'
            if 'tool' not in data or not data.get('tool'):
                for k in ('action', 'operation', 'name', 'tool_name', 'toolName', 'function', 'command'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['tool'] = str(data[k])
                    break
                if 'tool' not in data or not data.get('tool'):
                    args = data.get('arguments') or data.get('params') or data.get('args') or {}
                    if isinstance(args, dict):
                        if 'key' in args or 'hotkey' in args:
                            data['tool'] = 'press_key'
                        elif 'text' in args:
                            data['tool'] = 'type'
                        elif 'x' in args and 'y' in args:
                            data['tool'] = 'click'
                        elif 'direction' in args:
                            data['tool'] = 'scroll'
                        else:
                            data['tool'] = 'unknown'
                    else:
                        data['tool'] = 'unknown'
            if 'arguments' not in data or data.get('arguments') is None:
                for k in ('params', 'parameters', 'args', 'inputs', 'data'):
                    if k not in data:
                        continue
                    if not isinstance(data[k], dict):
                        continue
                    data['arguments'] = data[k]
                    break
                if 'arguments' not in data or data.get('arguments') is None:
                    data['arguments'] = {}
            if not data.get('purpose'):
                for k in ('description', 'target_description', 'reason', 'comment'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['purpose'] = str(data[k])
                    break
            if not data.get('expected_result'):
                for k in ('expected_state', 'expected_outcome', 'expected'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['expected_result'] = str(data[k])
                    break
            if data.get('depends_on') is None:
                data['depends_on'] = []
            elif isinstance(data.get('depends_on'), str):
                data['depends_on'] = [data['depends_on']]
            if isinstance(data.get('success_criteria'), str):
                data['success_criteria'] = [data['success_criteria']]
            elif data.get('success_criteria') is None:
                data['success_criteria'] = []
            val = data.get('on_failure', 'stop_and_report')
            if isinstance(val, FailureHandling):
                of = val.value
            else:
                of = str(val).split('.')[-1].strip().lower()
            if of in [e.value for e in FailureHandling]:
                data['on_failure'] = of
                return data
            data['on_failure'] = 'stop_and_report'
        return data


class FinalVerification(BaseModel):
    '''Final verification criteria evaluated across the consolidated execution report.'''

    required: bool = True
    criteria: List[str] = Field(default_factory=list)
    @model_validator(mode='before')
    @classmethod
    def normalize_criteria(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if isinstance(data.get('criteria'), str):
                data['criteria'] = [data['criteria']]
                return data
            if data.get('criteria') is None:
                data['criteria'] = []
        return data


class TaskPlan(BaseModel):
    '''
    Mandatory structured execution plan generated by Gemini and executed by the Orchestrator.
    Adheres strictly to the specification in Section 2.
    '''

    task_id: str = Field(default_factory=(lambda: str(uuid.uuid4())[:8]), description='Unique task correlation ID')
    goal: str = Field(description="Clear natural language statement of the user's overall goal")
    status: str = Field(default='planned', description="Initial plan status: 'planned'")
    steps: List[TaskStep] = Field(default_factory=list, description='Ordered list of execution steps')
    final_verification: FinalVerification = Field(default_factory=FinalVerification, description='Final verification requirements')
    created_at: float = Field(default_factory=time.time)
    revision_count: int = 0
    @model_validator(mode='before')
    @classmethod
    def normalize_plan(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if 'goal' not in data or not data.get('goal'):
                for k in ('main_goal', 'objective', 'task', 'description', 'purpose'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['goal'] = str(data[k])
                    break
                if 'goal' not in data or not data.get('goal'):
                    data['goal'] = 'Execute user requested task'
            if 'steps' not in data or not data.get('steps'):
                for k in ('actions', 'plan', 'steps_list', 'tasks'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['steps'] = data[k]
                    break
            if isinstance(data.get('steps'), dict):
                data['steps'] = [data['steps']]
            if 'task_id' not in data or not data.get('task_id'):
                data['task_id'] = str(uuid.uuid4())[:8]
        return data

    def get_step(self, step_id: str) -> Optional[TaskStep]:
        for s in self.steps:
            if s.step_id != step_id:
                continue
            return s


class StepResult(BaseModel):
    '''Recorded result for an individual tool step execution.'''

    step_id: str
    tool: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    purpose: str = ''
    status: StepStatus
    result: Optional[str] = None
    error: Optional[str] = None
    duration: float = 0.0
    retry_count: int = 0
    verification_passed: bool = False
    evidence: Optional[str] = None
    @model_validator(mode='before')
    @classmethod
    def normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict) and 'output' in data and 'result' not in data:
            data['result'] = data.pop('output')
        return data

    @property
    def output(self) -> str:
        return self.result or ''


class TaskExecutionReport(BaseModel):
    '''
    Consolidated execution report sent to Gemini for final verification and natural response generation.
    '''

    task_id: str
    goal: str
    status: TaskStatus
    total_duration: float = 0.0
    completed_steps: List[StepResult] = Field(default_factory=list)
    failed_steps: List[StepResult] = Field(default_factory=list)
    skipped_steps: List[StepResult] = Field(default_factory=list)
    step_results: Dict[str, StepResult] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    final_verification_passed: bool = False
    evidence: List[str] = Field(default_factory=list)
    summary: str = ''
    def to_readable_text(self) -> str:
        """Formats the report into clear text for Gemini's Final Verification prompt."""

        lines = ['=== TASK EXECUTION REPORT ===', f'Task ID: {self.task_id}', f'Goal: {self.goal}', f'Overall Status: {self.status.value.upper()}', f'Total Duration: {self.total_duration:.2f}s', f'Final Verification Passed: {'YES' if self.final_verification_passed else 'NO'}', '', '--- STEP EXECUTION EVIDENCE ---']
        for s in self.completed_steps:
            v_tag = 'VERIFIED SUCCESS' if s.verification_passed else 'UNVERIFIED'
            lines.append(f"✓ [{s.step_id}] Tool: '{s.tool}' ({v_tag}) Duration: {s.duration:.2f}s")
            lines.append(f'  Purpose: {s.purpose}')
            lines.append(f'  Actual Result: {s.result}')
            if s.evidence:
                lines.append(f'  Verification Evidence: {s.evidence}')
        for s in self.failed_steps:
            lines.append(f"✗ [{s.step_id}] Tool: '{s.tool}' (FAILED) Duration: {s.duration:.2f}s Retries: {s.retry_count}")
            lines.append(f'  Purpose: {s.purpose}')
            lines.append(f'  Error Details: {s.error}')
        for s in self.skipped_steps:
            lines.append(f"- [{s.step_id}] Tool: '{s.tool}' (SKIPPED due to prior failure)")
            lines.append(f'  Purpose: {s.purpose}')
        if self.errors:
            lines.append('')
            lines.append('--- RECORDED ERRORS ---')
            for err in self.errors:
                lines.append(f'! {err}')
        return '\n'.join(lines)


class VisibleTarget(BaseModel):
    '''Normalized interactable target detected in foreground screen observation.'''

    label: str = Field(description='Name or visible label of UI element')
    type: str = Field(default='element', description='Element type: file, folder, button, icon, window, menu, input')
    position: Dict[str, int] = Field(default_factory=(lambda: {'x': 0, 'y': 0}), description="Screen coordinates {'x': int, 'y': int}")
    confidence: float = Field(default=1.0, description='Visual grounding confidence score 0.0 to 1.0')
    bounds: Optional[List[int]] = Field(default=None, description='Bounding box [x, y, width, height]')
    value: Optional[str] = Field(default=None, description='Text value, document text, or input content')

class ScreenObservation(BaseModel):
    '''
    Structured snapshot of observed desktop state before/after an action.
    Adheres strictly to Section 2: active app, window, coordinates, targets, dialogs.
    '''

    active_application: str = Field(default='Unknown', description='Currently active foreground application')
    current_location: str = Field(default='Desktop', description='Current folder, URL, window title, or system state')
    visible_targets: List[VisibleTarget] = Field(default_factory=list, description='Visible UI elements and files with screen coordinates')
    dialogs: List[str] = Field(default_factory=list, description='Visible modal dialogs, warnings, or prompts')
    observation_timestamp: float = Field(default_factory=time.time, description='Timestamp of observation')
    state_confidence: float = Field(default=1.0, description='Overall confidence of observation')
    screenshot_path: Optional[str] = Field(default=None, description='Path to captured screenshot image')
    screen_dimensions: Dict[str, int] = Field(default_factory=(lambda: {'width': 1920, 'height': 1080}))
    cursor_position: Dict[str, int] = Field(default_factory=(lambda: {'x': 0, 'y': 0}))
    focused_text: Optional[str] = Field(default=None, description='Text content of active editor, document, or focused input field')
    summary: str = Field(default='', description='High-level text summary of observed screen state')
    open_windows: List[Dict[str, Any]] = Field(default_factory=list, description='List of currently open visible windows with title, process_name, pid, is_active')
    def format_summary_for_planner(self) -> str:
        lines = [f'Active Application: {self.active_application}', f'Current Location / Window: [{self.current_location}]', f'Screen Resolution: {self.screen_dimensions.get('width', 1920)}x{self.screen_dimensions.get('height', 1080)}', f'Cursor Position: ({self.cursor_position.get('x', 0)}, {self.cursor_position.get('y', 0)})']
        if self.open_windows:
            lines.append(f'Active Windows on Desktop (Total: {len(self.open_windows)}):')
            for w in self.open_windows[:15]:
                act_str = ' [ACTIVE/FOREGROUND]' if w.get('is_active') else ''
                lines.append(f'  - "{w.get('title', 'Unknown')}" ({w.get('process_name') or w.get('app_name', 'unknown')}){act_str}')
        if self.dialogs:
            lines.append(f'Modal Dialogs / Alerts: {', '.join(self.dialogs)}')
        if self.visible_targets:
            lines.append(f'Visible Targets ({len(self.visible_targets)}):')
            for t in self.visible_targets[:25]:
                pos = f'pos=({t.position.get('x', 0)}, {t.position.get('y', 0)})'
                conf = f'conf={t.confidence:.2f}'
                lines.append(f'  - [{t.type}] "{t.label}" {pos} {conf}')
        else:
            lines.append('Visible Targets: None explicitly detected in foreground.')
        return '\n'.join(lines)


class VisualActionStep(BaseModel):
    '''
    A single fine-grained visual computer control action within a receding-horizon plan.
    Adheres strictly to Section 5: strict action plan format.
    '''

    action_id: str = Field(description="Unique ID for this action, e.g., 'action_001'")
    tool: str = Field(description="Tool to use: 'mouse', 'keyboard', 'screenshot', 'click', 'desktop', 'open_app', etc.")
    operation: str = Field(default='', description="Operation: 'click', 'double_click', 'right_click', 'move', 'drag', 'scroll', 'type', 'press_key', 'hotkey', etc.")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="Action arguments, e.g. {'x': 120, 'y': 250}, {'text': 'report.pdf'}, {'key': 'ctrl+x'}")
    target_description: str = Field(default='', description='Natural language description of target element or goal of action')
    preconditions: List[str] = Field(default_factory=list, description='Conditions required before executing this action')
    expected_state: str = Field(default='', description='Expected screen state transition after executing action')
    requires_observation_after: bool = Field(default=True, description='Whether to capture new screen observation immediately following this action')
    failure_policy: str = Field(default='reobserve_and_replan', description="'reobserve_and_replan', 'retry_then_report', or 'stop_and_report'")
    status: StepStatus = StepStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    duration: float = 0.0
    retry_count: int = 0
    verification_passed: bool = False
    @model_validator(mode='before')
    @classmethod
    def normalize_action(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if 'action_id' not in data or not data.get('action_id'):
                for k in ('step_id', 'id', 'step', 'actionId', 'stepId', 'name'):
                    if k not in data:
                        continue
                    if data[k] is None:
                        continue
                    data['action_id'] = str(data[k])
                    break
                if 'action_id' not in data or not data.get('action_id'):
                    data['action_id'] = 'action_001'
            if 'tool' not in data or not data.get('tool'):
                for k in ('action', 'operation', 'name', 'tool_name', 'toolName', 'function'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['tool'] = str(data[k])
                    break
                if 'tool' not in data or not data.get('tool'):
                    args = data.get('arguments') or data.get('params') or {}
                    if isinstance(args, dict):
                        if 'key' in args or 'hotkey' in args:
                            data['tool'] = 'press_key'
                        elif isinstance(args, dict) and 'text' in args:
                            data['tool'] = 'type'
                        elif isinstance(args, dict) and 'direction' in args:
                            data['tool'] = 'scroll'
                        else:
                            data['tool'] = 'mouse'
            if 'arguments' not in data or data.get('arguments') is None:
                for k in ('params', 'parameters', 'args', 'inputs', 'data'):
                    if k not in data:
                        continue
                    if not isinstance(data[k], dict):
                        continue
                    data['arguments'] = data[k]
                    break
                if 'arguments' not in data or data.get('arguments') is None:
                    data['arguments'] = {}
            if not data.get('expected_state'):
                for k in ('expected_result', 'expected_outcome', 'expected'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['expected_state'] = str(data[k])
                    break
                if not data.get('expected_state'):
                    data['expected_state'] = 'Screen updates with resulting state'
            if 'preconditions' in data and isinstance(data['preconditions'], str):
                data['preconditions'] = [data['preconditions']]
        return data


class RecedingHorizonPlan(BaseModel):
    '''
    Structured plan returned by Gemini for next 1 to 3 immediate safe desktop actions.
    Adheres strictly to Sections 1, 3, 5, 7, and 10.
    '''

    task_id: str = Field(description='Task correlation ID')
    plan_id: str = Field(default_factory=(lambda: str(uuid.uuid4())[:8]), description='Unique plan ID')
    main_goal: str = Field(description='Persistent overall user goal')
    current_subgoal: str = Field(description='Immediate subgoal being addressed by this plan')
    observed_state_summary: str = Field(default='', description='Summary of screen state when this plan was created')
    reasoning: Optional[str] = Field(default='', description="Gemini's visual reasoning analysis of current screen and prior results")
    actions: List[VisualActionStep] = Field(default_factory=list, description='Next 1-3 immediate safe actions using ONLY permitted tools')
    verification_requirements: List[str] = Field(default_factory=list, description='Visual criteria needed to verify actions')
    next_decision: str = Field(default='Observe the resulting screen before planning the next dependent action')
    is_complete: bool = Field(default=False, description='True ONLY when Gemini visually verifies that the original main goal is completely satisfied')
    completion_status: str = Field(default='in_progress', description="'in_progress', 'goal_verified', 'goal_partially_completed', 'goal_failed', 'state_uncertain'")
    completion_explanation: Optional[str] = Field(default=None, description='Detailed visual evidence and reasoning for completion or failure')
    created_at: float = Field(default_factory=time.time)
    @model_validator(mode='before')
    @classmethod
    def normalize_horizon_plan(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if 'main_goal' not in data or not data.get('main_goal'):
                for k in ('goal', 'task', 'objective', 'description', 'purpose'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['main_goal'] = str(data[k])
                    break
                if 'main_goal' not in data or not data.get('main_goal'):
                    data['main_goal'] = 'Execute immediate user requested desktop action'
            if 'current_subgoal' not in data or not data.get('current_subgoal'):
                data['current_subgoal'] = data.get('main_goal', 'Execute immediate action')
            if 'actions' not in data or not data.get('actions'):
                for k in ('steps', 'plan', 'steps_list', 'tasks'):
                    if k not in data:
                        continue
                    if not data[k]:
                        continue
                    data['actions'] = data[k]
                    break
            if isinstance(data.get('actions'), dict):
                data['actions'] = [data['actions']]
            if 'task_id' not in data or not data.get('task_id'):
                data['task_id'] = str(uuid.uuid4())[:8]
        return data


class ActionExecutionResult(BaseModel):
    """
    Structured outcome of a single deterministic tool execution.
    Adheres strictly to Section 3 Phase E:
    - Task ID and plan ID
    - Action or step ID
    - Exact tool invoked
    - Actual arguments used
    - Whether the tool call succeeded or failed
    - Actual tool output
    - Error details, if any
    - Whether execution timed out
    - The step's execution status
    - Execution duration
    """

    task_id: str
    plan_id: str
    action_id: str
    tool: str
    operation: str = ''
    arguments: Dict[str, Any] = Field(default_factory=dict)
    success: bool
    output: str = ''
    error: Optional[str] = None
    is_timeout: bool = False
    status: StepStatus = StepStatus.COMPLETED
    duration: float = 0.0

class ExecutionBatchReport(BaseModel):
    '''
    Consolidated deterministic execution report returned to Gemini after executing a horizon plan batch.
    Contains actual results, exact tools, errors, whether execution halted early, and latest observation.
    Gemini uses this visual and empirical evidence to reason about the next plan.
    '''

    task_id: str
    plan_id: str
    action_results: List[ActionExecutionResult] = Field(default_factory=list)
    batch_success: bool = True
    halted_early: bool = False
    halt_reason: Optional[str] = None
    post_observation: Optional[Any] = None
    created_at: float = Field(default_factory=time.time)
    def to_summary_for_reasoning(self) -> str:
        lines = [f'=== BATCH EXECUTION REPORT (Plan ID: {self.plan_id}) ===', f'Task ID: {self.task_id}', f'Batch Overall Success: {'YES' if self.batch_success else 'NO'}']
        if self.halted_early:
            lines.append(f'⚠️ EXECUTION HALTED EARLY: {self.halt_reason}')
            lines.append('Subsequent dependent actions in this batch were halted.')
        lines.append('\n--- ACTION RESULTS ---')
        for res in self.action_results:
            status_symbol = '✓' if res.success else '✗'
            lines.append(f"{status_symbol} Action [{res.action_id}] Tool: '{res.tool}' (Operation: '{res.operation}') Status: {res.status.value.upper()} Duration: {res.duration:.2f}s")
            lines.append(f'  Arguments: {res.arguments}')
            lines.append(f'  Actual Tool Output: {res.output}')
            if res.error:
                lines.append(f'  Error: {res.error}')
            if not res.is_timeout:
                continue
            lines.append('  Timed Out: YES')
            continue
        if self.post_observation:
            lines.append('\n--- UPDATED SCREEN OBSERVATION ---')
            if hasattr(self.post_observation, 'format_summary_for_planner'):
                lines.append(self.post_observation.format_summary_for_planner())
            else:
                lines.append(str(self.post_observation))
        return '\n'.join(lines)


class StateTransitionRecord(BaseModel):
    '''Maintains pre-action vs post-action verification record according to Section 8.'''

    step_or_action_id: str
    previous_state_summary: str
    intended_action: str
    action_result: str
    expected_state: str
    actual_state_summary: str
    transition_verified: bool
    verification_notes: str = ''
    timestamp: float = Field(default_factory=time.time)

class TaskContext(BaseModel):
    '''
    Persistent task context maintained across all planning and observation cycles.
    Adheres strictly to Section 1, 7 & 10 for universal multi-step and multi-application tasks.
    '''

    task_id: str = Field(default_factory=(lambda: str(uuid.uuid4())[:8]))
    original_request: str = Field(description='Raw user query')
    main_goal: str = Field(description='Structured high-level goal')
    required_outcome: str = ''
    completion_criteria: List[str] = Field(default_factory=list)
    constraints_and_permissions: List[str] = Field(default_factory=list)
    subgoals: List[str] = Field(default_factory=list, description='Decomposed sequence of subgoals toward the main goal')
    current_subgoal: str = ''
    completed_subgoals: List[str] = Field(default_factory=list)
    remaining_subgoals: List[str] = Field(default_factory=list)
    target_applications: List[str] = Field(default_factory=list, description='Applications involved in this task')
    context_variables: Dict[str, Any] = Field(default_factory=dict, description='Variables transferred between apps (e.g. copied text, URLs)')
    current_observed_state: Optional[ScreenObservation] = None
    completed_actions: List[Dict[str, Any]] = Field(default_factory=list)
    failed_actions: List[Dict[str, Any]] = Field(default_factory=list)
    actual_action_results: List[Dict[str, Any]] = Field(default_factory=list)
    state_transitions: List[StateTransitionRecord] = Field(default_factory=list)
    previous_and_current_plans: List[Dict[str, Any]] = Field(default_factory=list)
    retry_counts: Dict[str, int] = Field(default_factory=dict)
    pending_objectives: List[str] = Field(default_factory=list)
    verification_evidence: List[str] = Field(default_factory=list)
    is_cancelled: bool = False
    is_timeout: bool = False
    started_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    source_location: Optional[str] = None
    destination_location: Optional[str] = None
    target_file_or_element: Optional[str] = None
    def mark_updated(self):
        self.updated_at = time.time()

    @property
    def goal(self) -> str:
        return self.main_goal or self.original_request


