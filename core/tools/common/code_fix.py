'''
Tools/code_fix.py - Code Intelligence Tool Router
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tool prefix : code_agent:
IS_SILENT   : False

Sub-commands:
  code_agent:fix              → Auto-capture error from clipboard/screen and fix
  code_agent:fix|ERROR TEXT   → Fix with explicit error text
  code_agent:create|DESC      → Create a new project from description
  code_agent:explain          → Explain code from clipboard
  code_agent:explain|SNIPPET  → Explain specific code snippet
  code_agent:setup|D|C|V      → Save preferences (dir|capture_mode|verify_mode)
'''

import os
import sys
import pathlib
TOOL_PREFIX = 'code_agent:'
IS_SILENT = False

def run(query: str='') -> str:
    """
    Entry point called by Tools/__init__.py handle_tool().
    'query' is everything AFTER 'code_agent:'.
    """

    try:
        tools_dir = pathlib.Path(__file__).parent.resolve()
        for p in tools_dir.parent.parent, tools_dir.parent:
            p_str = str(p)
            if p_str not in sys.path:
                sys.path.append(p_str)
        from code_agent import dispatch
        query = query.strip()
        if '|' in query:
            mode, rest = query.split('|', 1)
        else:
            mode = query
            rest = ''
        mode = mode.strip().lower() or 'create'
        return dispatch(mode, rest.strip())
    except ImportError as e:
        return f'❌ Code agent import failed: {e}. Please ensure dependencies are installed.'
    except Exception as e:
        return f'❌ Code agent error: {e}'

