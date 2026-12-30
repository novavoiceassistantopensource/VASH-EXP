'''
core/agent/planner.py — Task planner converting natural-language goals into structured action steps.
'''

import os
import re
import json
import logging
from typing import (List, Dict, Optional, Any)
from core.agent.schema import (Action, ActionStep, ActionPlan, Target, TargetType, StepStatus)
from core.agent.registry import ActionRegistry
from core.perception.state import ComputerState
log = logging.getLogger('Core.Agent.Planner')

class AgentPlanner:
    '''Translates high-level natural language goals into iterative, structured action steps.'''

    def __init__(self):
        self.api_key = os.getenv('GOOGLE_API_KEY', '').strip() or os.getenv('GROQ_API_KEY', '').strip() or os.getenv('OPENROUTER_API_KEY', '').strip()

    def plan_next_step(self, goal: str, state: ComputerState, history_trace: List[Dict[str, Any]], step_number: int) -> Optional[Action]:
        '''
        Determines the next structured action to take based on the goal,
        current computer state, and past execution history.
        '''

        heuristic_action = self._check_fast_heuristics(goal, state, history_trace, step_number)
        if heuristic_action:
            return heuristic_action
        llm_action = self._query_llm_planner(goal, state, history_trace, step_number)
        return llm_action

    def _check_fast_heuristics(self, goal: str, state: ComputerState, history_trace: List[Dict[str, Any]], step_number: int) -> Optional[Action]:
        '''Handles common, unambiguous patterns instantaneously.'''

        g_lower = goal.strip().lower()
        if step_number == 1 and g_lower.startswith(('open ', 'launch ', 'start ')):
            words = g_lower.split()
            if len(words) == 2:
                app_target = words[1].strip()
                return Action(action='open_app', params={'app_name': app_target})
        if step_number == 1 and g_lower.startswith(('close ', 'quit ', 'kill ')):
            words = g_lower.split()
            if len(words) == 2:
                app_target = words[1].strip()
                return Action(action='close_app', params={'app_name': app_target})
        if ('screenshot' in g_lower or 'screen capture' in g_lower) and not history_trace:
            return Action(action='screenshot', params={})
        if 'lock' in g_lower and ('pc' in g_lower or 'laptop' in g_lower or 'system' in g_lower or 'screen' in g_lower):
            return Action(action='lock_system')

    def _query_llm_planner(self, goal: str, state: ComputerState, history_trace: List[Dict[str, Any]], step_number: int) -> Optional[Action]:
        '''Queries LLM with goal, available actions, and perceived computer state.'''

        actions_catalog = ActionRegistry.list_actions()
        actions_str = json.dumps([a['action'] for a in actions_catalog])
        state_summary = state.format_summary_for_planner(max_elements=30)
        history_str = json.dumps(history_trace[-4:]) if history_trace else 'None (Step 1)'
        prompt = f'\nYou are the planner for NOVA, an autonomous Windows Computer-Use Agent.\nGoal: "{goal}"\nCurrent Step Number: {step_number}\n\nPerceived Computer State:\n{state_summary}\n\nExecution History so far:\n{history_str}\n\nAvailable Actions:\n{actions_str}\n\nDecide the single next logical action to advance toward the goal.\nRespond strictly in JSON format:\n{{\n  "thought": "<concise explanation of reasoning>",\n  "is_goal_complete": false (or true if the goal is fully achieved),\n  "action": "<action_name from available actions>",\n  "target": {{\n    "type": "ui_element" or "coordinates" or "app" or "file" or "window" or "none",\n    "name": "<name of button, app, file, or target>"\n  }},\n  "params": {{ <key-value parameters for this action> }},\n  "expected_outcome": "<what state change you expect to verify>"\n}}\n\nRules:\n1. Output valid raw JSON only. Do NOT wrap in markdown or backticks.\n2. If the goal has been achieved, set "is_goal_complete": true and "action": "wait", "params": {{"seconds": 0}}.\n3. Do not assume blind coordinates when a named UI element exists.\n'
        g_key = os.getenv('GOOGLE_API_KEY', '').strip()
        if g_key:
            try:
                from google import genai
                from google.genai import types
                client = genai.Client(api_key=g_key)
                cfg = types.GenerateContentConfig(automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
                response = client.models.generate_content(model='gemini-2.5-flash', contents=[prompt], config=cfg)
                txt = response.text.strip()
                action = self._parse_planner_json(txt)
                if action:
                    return action
            except Exception as e:
                log.warning(f'Gemini planner query failed: {e}')
        groq_key = os.getenv('GROQ_API_KEY', '').strip()
        if groq_key:
            try:
                import groq
                client = groq.Groq(api_key=groq_key)
                resp = client.chat.completions.create(model='llama-3.3-70b-versatile', messages=[{'role': 'user', 'content': prompt}], temperature=0.1, max_tokens=400)
                txt = resp.choices[0].message.content.strip()
                action = self._parse_planner_json(txt)
                if action:
                    return action
            except Exception as e:
                log.warning(f'Groq planner query failed: {e}')

    def _parse_planner_json(self, raw_txt: str) -> Optional[Action]:
        try:
            clean = raw_txt.strip()
            if clean.startswith('```'):
                clean = re.sub('^```(?:json)?\\n', '', clean)
                clean = re.sub('\\n```$', '', clean)
            data = json.loads(clean.strip())
            if data.get('is_goal_complete'):
                return
            action_name = data.get('action')
            if not action_name:
                return
            return ActionRegistry.validate_action(data)
        except Exception as e:
            log.warning(f'Failed to parse planner JSON: {raw_txt} ({e})')


