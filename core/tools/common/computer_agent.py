'''
core/tools/common/computer_agent.py — Universal Computer-Use Agent tool bridge for NOVA.
Enables NOVA to understand and execute natural language computer goals without dedicated hardcoded functions.
'''

import logging
from typing import Optional
from core.agent.task_manager import get_computer_agent
from core.tools.executor import emit_progress
from core.context.session_context import get_session
log = logging.getLogger('Core.Tools.ComputerAgent')
TOOL_PREFIX = 'agent:'
IS_SILENT = False

def run(query: str='') -> str:
    '''
    Main entrypoint for the Computer-Use Agent.
    Usage:
      agent:Open Chrome and go to YouTube
      agent:Find the latest PDF in Downloads and open it
      agent:Organize my Downloads folder
      agent:cancel
    '''

    goal = query.strip()
    if not goal:
        return 'Sir, please specify what you would like me to accomplish on your laptop.'
    session = get_session()
    if goal.lower() in ('cancel', 'stop', 'abort', 'wait'):
        if session:
            session.tool_cancel_flag.set()
        log.info('🛑 [AGENT CANCEL] Cancel signal dispatched to Computer Agent.')
        return 'I have stopped the current computer task, Sir.'
    if session:
        session.tool_cancel_flag.clear()
    emit_progress(f"Starting computer task: '{goal}'...")
    agent = get_computer_agent()
    def _on_progress(msg: str):
        emit_progress(msg)

    result = agent.run_goal(goal, progress_callback=_on_progress)
    if result.get('success'):
        return f'Task completed successfully, Sir: {result.get('message')} (Steps: {result.get('steps_executed')}, Time: {result.get('duration'):.1f}s).'
    return f'Sir, I encountered an issue while executing the task: {result.get('message')} (Trace logged in {result.get('audit_file')}).'

