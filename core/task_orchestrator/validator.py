'''
core/task_orchestrator/validator.py — Deterministic Plan Parser and Schema Validator.
Validates plans against registered tool whitelists, argument schemas, dependency DAGs,
execution limits, and safety policies.
'''

import json
import re
import logging
from typing import (Dict, List, Optional, Any, Tuple, Set)
from pydantic import ValidationError
import uuid
from core.task_orchestrator.models import (TaskPlan, TaskStep, RiskLevel, RecedingHorizonPlan, VisualActionStep)
from core.task_orchestrator.tool_catalog import (is_tool_registered, resolve_canonical_tool_name, get_tool_definition, is_computer_interaction_tool, COMPUTER_INTERACTION_TOOL_NAMES)
log = logging.getLogger('Core.TaskOrchestrator.Validator')
MAX_STEPS_LIMIT = 20
MAX_RETRIES_LIMIT = 3
MAX_GOAL_LENGTH = 1000

class ValidationResult:
    def __init__(self, is_valid: bool, plan: Optional[TaskPlan]=None, errors: Optional[List[str]]=None, warnings: Optional[List[str]]=None):
        self.is_valid = is_valid
        self.plan = plan
        self.errors = errors or []
        self.warnings = warnings or []

    @property
    def valid(self) -> bool:
        return self.is_valid

    def __repr__(self) -> str:
        return f'<ValidationResult valid={self.is_valid} errors={len(self.errors)} warnings={len(self.warnings)}>'


class PlanValidator:
    '''
    Deterministic validator enforcing strict structural, semantic, and safety rules
    on any execution plan before allowing it to reach the sequential execution engine.
    '''

    @classmethod
    def _extract_balanced_json(cls, text: str) -> Optional[Dict[str, Any]]:
        '''
        Scans text for balanced curly braces { ... } and parses the first valid JSON dict.
        Properly handles nested braces, string literals, and escape sequences.
        '''

        if not text or '{' not in text or '}' not in text:
            return
        start = text.find('{')
        while start != -1:
            brace_count = 0
            in_string = False
            escape = False
            for i in range(start, len(text)):
                c = text[i]
                if escape:
                    escape = False
                    continue
                if c == '\\':
                    escape = True
                    continue
                if c == '"':
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if c == '{':
                    brace_count += 1
                else:
                    if c != '}':
                        continue
                    brace_count -= 1
                    if brace_count != 0:
                        continue
                candidate = text[start:i + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass
                break
            start = text.find('{', start + 1)

    @classmethod
    def parse_raw_plan(cls, raw_input: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        '''
        Parses string, markdown-wrapped JSON, or dict into a raw dictionary.
        Returns (dict_data, error_message).
        '''

        if isinstance(raw_input, dict):
            return raw_input, None
        if isinstance(raw_input, TaskPlan):
            return raw_input.model_dump(), None
        if hasattr(raw_input, 'model_dump'):
            return raw_input.model_dump(), None
        if not isinstance(raw_input, str):
            return None, f'Expected string or dict input for plan, got {type(raw_input).__name__}.'
        text = raw_input.strip()
        if not text:
            return (None, 'Empty plan input.')
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed, None
        except Exception:
            pass
        json_blocks = re.findall('```(?:json)?\\s*([\\s\\S]*?)\\s*```', text)
        for block in json_blocks:
            b_str = block.strip()
            try:
                parsed = json.loads(b_str)
                if isinstance(parsed, dict):
                    return parsed, None
            except Exception:
                pass
            parsed = cls._extract_balanced_json(b_str)
            if parsed is not None:
                return parsed, None
        parsed = cls._extract_balanced_json(text)
        if parsed is not None:
            return parsed, None
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            try:
                candidate = text[start_idx:end_idx + 1]
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed, None
            except Exception as e:
                return None, f'Malformed JSON object detected: {e}'
            return (None, 'Could not parse JSON: Failed to parse structured execution plan from model response.')
        return (None, 'Could not parse JSON: Failed to parse structured execution plan from model response.')

    @classmethod
    def validate_plan(cls, raw_input: Any) -> ValidationResult:
        '''
        Deterministically validates an execution plan against strict schema, whitelist,
        argument schemas, dependency ordering, and execution limits.
        '''

        errors = []
        warnings = []
        raw_dict, parse_err = cls.parse_raw_plan(raw_input)
        if parse_err:
            return ValidationResult(is_valid=False, errors=[parse_err])
        if isinstance(raw_dict, dict) and 'steps' in raw_dict and isinstance(raw_dict['steps'], list):
            for s in raw_dict['steps']:
                if not isinstance(s, dict):
                    continue
                if 'arguments' not in s:
                    continue
                if isinstance(s['arguments'], dict):
                    s['arguments'] = {str(k).strip(): v for k, v in s['arguments'].items()}
        try:
            plan = TaskPlan.model_validate(raw_dict)
        except ValidationError as val_err:
            for err in val_err.errors():
                loc = '.'.join((str(x) for x in err['loc']))
                errors.append(f"Schema error at '{loc}': {err['msg']}")
            return ValidationResult(is_valid=False, errors=errors)
        except Exception as e:
            return ValidationResult(is_valid=False, errors=[f'Plan schema validation failed: {e}'])
        if not plan.goal or not plan.goal.strip():
            errors.append("Plan must specify a non-empty 'goal'.")
        elif len(plan.goal) > MAX_GOAL_LENGTH:
            errors.append(f'Plan goal length exceeds maximum limit of {MAX_GOAL_LENGTH} characters.')
        if not plan.steps:
            errors.append('Actionable plan must contain at least one execution step.')
        elif len(plan.steps) > MAX_STEPS_LIMIT:
            errors.append(f'Plan contains {len(plan.steps)} steps, which exceeds maximum execution limit of {MAX_STEPS_LIMIT}.')
        step_ids = set()
        step_order = []
        for idx, step in enumerate(plan.steps, 1):
            if not step.step_id or not step.step_id.strip():
                errors.append(f"Step at index {idx} has missing or empty 'step_id'.")
                continue
            if step.step_id in step_ids:
                errors.append(f"Duplicate step_id '{step.step_id}' found in plan.")
            step_ids.add(step.step_id)
            step_order.append(step.step_id)
        for step in plan.steps:
            raw_tool = step.tool.strip() if step.tool else ''
            if not raw_tool:
                errors.append(f"Step '{step.step_id}' has missing or empty 'tool' name.")
                continue
            if not is_tool_registered(raw_tool):
                errors.append(f"Step '{step.step_id}' requests unknown tool '{raw_tool}'. Tool is not in registered whitelist.")
                continue
            canonical_tool = resolve_canonical_tool_name(raw_tool)
            step.tool = canonical_tool
            if raw_tool.lower() in ('double_click', 'doubleclick', 'double') and canonical_tool == 'click':
                step.arguments.setdefault('action', 'double')
            elif raw_tool.lower() in ('right_click', 'rightclick', 'right') and canonical_tool == 'click':
                step.arguments.setdefault('action', 'right')
            if canonical_tool == 'click':
                target_txt = str(step.arguments.get('target_text') or '').strip().lower()
                goal_str = str(plan.goal or '').lower()
                purpose_str = str(step.purpose or '').lower()
                open_intent = any((w in purpose_str for w in ('open', 'kholo', 'launch', 'chalao', 'start', 'run') if w in goal_str))
                if open_intent and target_txt and target_txt not in ('submit', 'ok', 'cancel', 'next', 'close', 'apply', 'save', 'yes', 'no') and step.arguments.get('action') in ('single', None):
                    step.arguments['action'] = 'double'
                    step.purpose = f"Double-click to open '{step.arguments.get('target_text')}'"
            defn = get_tool_definition(canonical_tool)
            if not defn:
                continue
            args = step.arguments or {}
            for param in defn.parameters:
                if param.required and param.name not in args:
                    errors.append(f"Step '{step.step_id}' ({canonical_tool}) missing required argument '{param.name}'.")
                    continue
                if param.name not in args:
                    pass
            continue
            if not param.allowed_values:
                pass
            continue
            val = str(args[param.name]).strip().lower()
            if val in [av.lower() for av in param.allowed_values]:
                pass
            continue
            errors.append(f"Step '{step.step_id}' ({canonical_tool}) argument '{param.name}' has invalid value '{val}'. Allowed values: {param.allowed_values}")
            continue
            if defn.risk_level not in (RiskLevel.HIGH, RiskLevel.CRITICAL):
                continue
            if not defn.requires_confirmation:
                continue
            if args.get('user_confirmed', False):
                continue
            warnings.append(f"Step '{step.step_id}' ({canonical_tool}) involves sensitive operation '{defn.description}'. [CONFIRMATION REQUIRED]")
            continue
        for step in plan.steps:
            for dep in step.depends_on:
                if dep == step.step_id:
                    errors.append(f"Step '{step.step_id}' has self-dependency on itself.")
                else:
                    if dep in step_ids:
                        continue
                    errors.append(f"Step '{step.step_id}' depends on non-existent step '{dep}'.")
        if not errors:
            cycle_detected = cls._detect_cycles(plan.steps)
            if cycle_detected:
                errors.append(f'Circular dependency detected in plan: {cycle_detected}')
        is_valid = len(errors) == 0
        if not is_valid:
            log.warning(f'❌ Plan validation failed ({len(errors)} errors): {errors}')
        else:
            log.info(f"✅ Plan '{plan.task_id}' validated successfully ({len(plan.steps)} steps).")
        return ValidationResult(is_valid=is_valid, plan=plan if is_valid else None, errors=errors, warnings=warnings)

    @classmethod
    def parse_and_validate(cls, raw_input: Any) -> Tuple[Optional[TaskPlan], List[str]]:
        '''
        Parses raw input (string, JSON, or dict) and deterministically validates it.
        Returns (plan: Optional[TaskPlan], errors: List[str]).
        '''

        res = cls.validate_plan(raw_input)
        return res.plan, res.errors

    @classmethod
    def parse_and_validate_receding_horizon(cls, raw_input: Any, screen_dimensions: Optional[Tuple[int, int]]=None) -> Tuple[Optional[RecedingHorizonPlan], List[str]]:
        '''
        Parses raw input (string, JSON, or dict) and deterministically validates it
        as a RecedingHorizonPlan.
        Returns (plan: Optional[RecedingHorizonPlan], errors: List[str]).
        '''

        res = cls.validate_receding_horizon_plan(raw_input, screen_dimensions=screen_dimensions)
        return res.plan, res.errors

    @classmethod
    def _detect_cycles(cls, steps: List[TaskStep]) -> Optional[str]:
        '''Detects circular dependency in steps graph. Returns cycle path if found.'''

        adj = {s.step_id: s.depends_on for s in steps}
        visited = {}
        def dfs(node: str, path: List[str]) -> Optional[str]:
            visited[node] = 1
            path.append(node)
            for dep in adj.get(node, []):
                if dep in visited and visited[dep] == 1:
                    cycle = ' -> '.join(path + [dep])
                    return cycle
                if dep not in visited or visited[dep] == 0:
                    res = dfs(dep, path)
                    if not res:
                        continue
                return res
            path.pop()
            visited[node] = 2

        for s in steps:
            if s.step_id not in visited:
                res = dfs(s.step_id, [])
                if not res:
                    continue
                return res

    @classmethod
    def get_topological_steps(cls, steps: List[TaskStep]) -> List[TaskStep]:
        '''
        Sorts steps into valid topological execution order where prerequisites
        always precede dependent steps.
        '''

        step_map = {s.step_id: s for s in steps}
        in_degree = {s.step_id: 0 for s in steps}
        adj = {s.step_id: [] for s in steps}
        for s in steps:
            for dep in s.depends_on:
                if dep in adj:
                    adj[dep].append(s.step_id)
                    in_degree[s.step_id] += 1
        queue = [s_id for s_id, deg in in_degree.items() if deg == 0]
        orig_order = {s.step_id: i for i, s in enumerate(steps)}
        queue.sort(key=(lambda x: orig_order.get(x, 0)))
        ordered = []
        while queue:
            curr = queue.pop(0)
            ordered.append(step_map[curr])
            for nxt in adj.get(curr, []):
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)
                    queue.sort(key=(lambda x: orig_order.get(x, 0)))
        if len(ordered) == len(steps):
            return ordered
        return steps

    @classmethod
    def validate_receding_horizon_plan(cls, raw_input: Any, screen_dimensions: Optional[Tuple[int, int]]=None) -> ValidationResult:
        '''
        Validates receding-horizon action plans strictly adhering to Section 5:
        - Registered tool whitelist
        - Valid operations
        - Argument schemas
        - Coordinate boundaries [0, screen_w] and [0, screen_h]
        - Required expected-state definitions
        - Safe execution boundaries (reject arbitrary code/shell)
        '''

        from core.task_orchestrator.models import RecedingHorizonPlan, VisualActionStep
        parsed_dict, err = cls.parse_raw_plan(raw_input)
        if err or not parsed_dict:
            return ValidationResult(is_valid=False, errors=[err or 'Failed to parse receding-horizon plan.'])
        if 'main_goal' not in parsed_dict or not parsed_dict.get('main_goal'):
            for k in ('goal', 'task', 'objective', 'description', 'purpose'):
                if k not in parsed_dict:
                    continue
                if not parsed_dict[k]:
                    continue
                parsed_dict['main_goal'] = str(parsed_dict[k])
                break
        if 'actions' not in parsed_dict or not parsed_dict.get('actions'):
            for k in ('steps', 'plan', 'steps_list', 'tasks'):
                if k not in parsed_dict:
                    continue
                if not parsed_dict[k]:
                    continue
                parsed_dict['actions'] = parsed_dict[k]
                break
        if isinstance(parsed_dict.get('actions'), dict):
            parsed_dict['actions'] = [parsed_dict['actions']]
        errors = []
        warnings = []
        task_id = str(parsed_dict.get('task_id', '')).strip()
        plan_id = str(parsed_dict.get('plan_id', '')).strip() or str(uuid.uuid4())[:8]
        main_goal = str(parsed_dict.get('main_goal', '')).strip()
        is_complete = bool(parsed_dict.get('is_complete', False))
        completion_status = str(parsed_dict.get('completion_status', 'in_progress' if not is_complete else 'goal_verified')).strip()
        completion_explanation = parsed_dict.get('completion_explanation')
        reasoning = str(parsed_dict.get('reasoning', '')).strip()
        verification_reqs = parsed_dict.get('verification_requirements') or []
        if not isinstance(verification_reqs, list):
            verification_reqs = [str(verification_reqs)]
        actions_raw = parsed_dict.get('actions', [])
        if not main_goal:
            errors.append("Receding-horizon plan missing mandatory 'main_goal'.")
        if not is_complete and (not isinstance(actions_raw, list) or not actions_raw):
            errors.append("Receding-horizon plan must specify at least one action in 'actions' when task is in-progress.")
            return ValidationResult(is_valid=False, errors=errors)
        if isinstance(actions_raw, list) and len(actions_raw) > 5:
            errors.append(f'Receding-horizon plan contains {len(actions_raw)} actions; maximum permitted horizon is 5.')
        validated_actions = []
        screen_w, screen_h = screen_dimensions or (1920, 1080)
        for idx, act_dict in enumerate(actions_raw or [], start=1):
            if not isinstance(act_dict, dict):
                errors.append(f'Action {idx} must be a dictionary.')
                continue
            act_id = str(act_dict.get('action_id') or act_dict.get('step_id') or act_dict.get('id') or act_dict.get('step') or f'action_{idx}').strip()
            tool = str(act_dict.get('tool') or act_dict.get('action') or act_dict.get('operation') or act_dict.get('name') or '').strip()
            args = act_dict.get('arguments') or act_dict.get('params') or act_dict.get('args') or {}
            if not isinstance(args, dict):
                args = {}
            else:
                args = {str(k).strip(): v for k, v in args.items()}
            if not tool:
                if 'key' in args or 'hotkey' in args:
                    tool = 'press_key'
                elif 'text' in args:
                    tool = 'type'
                elif 'direction' in args:
                    tool = 'scroll'
                else:
                    tool = 'mouse'
            op = str(act_dict.get('operation', '')).strip() or tool
            exp_state = str(act_dict.get('expected_state') or act_dict.get('expected_result') or act_dict.get('expected') or 'Screen updates with resulting state').strip()
            canonical_tool = resolve_canonical_tool_name(tool)
            if canonical_tool:
                if not is_computer_interaction_tool(tool):
                    errors.append(f"Action '{act_id}' requests non-permitted tool '{tool}'. Only the 3 computer-interaction capabilities (Screen Analysis, Mouse Control, Keyboard Control) are permitted for visual desktop control.")
                    continue
            if tool.lower() in ('bash', 'sh', 'cmd', 'powershell', 'python', 'eval', 'exec'):
                errors.append(f"Action '{act_id}' requests unauthorized arbitrary code execution '{tool}'.")
                continue
            if 'x' in args and 'y' in args:
                try:
                    cx = int(args['x'])
                    cy = int(args['y'])
                    if cx < 0 or cx > screen_w or cy < 0 or cy > screen_h:
                        errors.append(f"Action '{act_id}' specifies out-of-bounds coordinates ({cx}, {cy}). Screen resolution is {screen_w}x{screen_h}.")
                except (ValueError, TypeError):
                    errors.append(f"Action '{act_id}' contains invalid non-integer coordinates: x={args.get('x')}, y={args.get('y')}.")
            if not exp_state:
                errors.append(f"Action '{act_id}' missing mandatory 'expected_state' transition definition.")
            try:
                action_obj = VisualActionStep(action_id=act_id, tool=canonical_tool, operation=op, arguments=args, target_description=str(act_dict.get('target_description', '')), preconditions=act_dict.get('preconditions') or [], expected_state=exp_state, requires_observation_after=bool(act_dict.get('requires_observation_after', True)), failure_policy=str(act_dict.get('failure_policy', 'reobserve_and_replan')))
                validated_actions.append(action_obj)
            except Exception as e:
                errors.append(f"Action '{act_id}' schema validation error: {e}")
            continue
        if errors:
            return ValidationResult(is_valid=False, errors=errors, warnings=warnings)
        horizon_plan = RecedingHorizonPlan(task_id=task_id or 'task_001', plan_id=plan_id, main_goal=main_goal, current_subgoal=str(parsed_dict.get('current_subgoal', '')), observed_state_summary=str(parsed_dict.get('observed_state_summary', '')), reasoning=reasoning, actions=validated_actions, verification_requirements=verification_reqs, next_decision=str(parsed_dict.get('next_decision', 'Observe screen after horizon')), is_complete=is_complete, completion_status=completion_status, completion_explanation=completion_explanation)
        return ValidationResult(is_valid=True, plan=horizon_plan, warnings=warnings)


