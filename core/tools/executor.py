'''
core/tools/executor.py — Unified tool extraction, threading, cancellation, and execution engine.
'''

import os
import re
import sys
import time
import ctypes
import inspect
import logging
import threading
import importlib
from typing import (Optional, List, Dict, Any, Tuple)
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Core.Tools.Executor')
TOOL_TAG = '[TOOL:'
TOOL_END = ']'
SILENT_TOOLS = {'key', 'type', 'click', 'avatar', 'scroll', 'desktop', 'gui_lock', 'user_choice', 'face_emotion', 'set_wallpaper', 'write_in_notepad'}
_running_tool_threads = set()
_lock = threading.Lock()

def _kill_thread(thread_id: int, exctype=SystemExit):
    if not inspect.isclass(exctype):
        return
    res = ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_long(thread_id), ctypes.py_object(exctype))
    if res == 0:
        return
    if res != 1:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(thread_id, None)

def cancel_running_tools():
    '''Cancel all actively executing tool worker threads.'''

    log.info('🛑 Request to cancel all running tool threads received.')
    with _lock:
        for tid in list(_running_tool_threads):
            try:
                _kill_thread(tid, SystemExit)
                log.info(f'Sent cancellation exception to tool thread {tid}')
            except Exception as e:
                log.warning(f'Error terminating thread {tid}: {e}')
                continue
        _running_tool_threads.clear()

def is_silent(tool_name: str) -> bool:
    '''Returns True if the tool performs UI/hardware actions without vocal response.'''

    t_clean = tool_name.replace('[TOOL:', '').replace('[tool:', '').replace(']', '').strip().lower()
    prefix = t_clean.split(':')[0] if ':' in t_clean else t_clean.split('|')[0]
    return prefix.strip() in SILENT_TOOLS

def extract_tool(text: str) -> Optional[str]:
    '''Extracts first [TOOL:name:args] block from model response.'''

    tools = extract_all_tools(text)
    if tools:
        return tools[0]

def _clean_tool_candidate(raw: str) -> str:
    '''Cleans tool tag string, removing trailing conversational words or unclosed formatting.'''

    c = raw.strip()
    c = re.sub('\\s+(?:karti|karta|karunga|karungi|kholti|kholta|dikhata|dikhati|bhejti|dekh|raha|rahi|hoon|hai|ji|boss|sir)\\b.*$', '', c, flags=re.IGNORECASE).strip()
    return c.rstrip('.?!,; ')

def extract_all_tools(text: str, allow_unclosed: bool = True) -> List[str]:
    '''Extracts all [TOOL:name:args] blocks from model response with high resilience.'''

    if not text:
        return []
    pattern = '\\[TOOL\\s*:\\s*(.*?)\\]'
    matches = re.findall(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    if matches:
        cleaned = [_clean_tool_candidate(m) for m in matches if m.strip()]
        return [c for c in cleaned if c]
    if not allow_unclosed:
        return []
    unclosed_pattern = '\\[TOOL\\s*:\\s*([^\\]\\r\\n]+)'
    unclosed_matches = re.findall(unclosed_pattern, text, flags=re.IGNORECASE)
    if unclosed_matches:
        cleaned = [_clean_tool_candidate(m) for m in unclosed_matches if m.strip()]
        return [c for c in cleaned if c]
    return []

def emit_progress(msg: str, status: Optional[str]=None):
    '''Broadcasts tool progress update to active UI clients.'''

    log.info(f'⚡ [Tool Progress] {msg}')
    safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
    safe_bridge_emit('toolProgress', msg)

def execute_tool_module(module_name: str, query: str='', requires_query: bool=True, package: str='core.tools.common') -> Any:
    '''Imports tool module and runs run() or run(query).'''

    try:
        mod = importlib.import_module(module_name, package=package)
        if hasattr(mod, 'run'):
            if requires_query and query:
                return mod.run(query)
            return mod.run()
        if hasattr(mod, 'execute'):
            if requires_query and query:
                return mod.execute(query)
            return mod.execute()
        return f'Error: Tool module {module_name} has no run() or execute() entrypoint.'
    except Exception as e:
        log.error(f'Execution error in {module_name}: {e}')
        return f'Error executing tool {module_name}: {e}'

def is_tool_allowed_for_variant(tool_name_str: str, variant: str='elite') -> bool:
    '''Check licensing tier and capability flag allowance.'''

    t_lower = tool_name_str.strip().lower()
    prefix = t_lower.split(':')[0] if ':' in t_lower else t_lower.split('|')[0]
    prefix = prefix.strip()
    try:
        from core.licensing.capabilities import CapabilityRegistry
        caps = CapabilityRegistry.get_instance().current
        if prefix in ('screen_monitor', 'read_screen', 'analyze_vision', 'vision') and not caps.screen_awareness and variant.lower() not in ('elite', 'advanced'):
            return False
        if prefix in ('avatar', 'face_emotion') and not caps.character and variant.lower() not in ('elite', 'advanced'):
            return False
        if prefix in ('code_agent', 'code_fix', 'website_maker', 'research_report', 'shop_analyze', 'video_summary', 'automation', 'run_automation') and not caps.advanced_tools and variant.lower() not in ('elite', 'advanced'):
            return False
    except Exception:
        pass
    var = variant.strip().lower()
    if var not in ('base', 'standard', 'premium', 'advanced', 'elite'):
        var = 'elite'
    basic_prefixes = {'app', 'key', 'lock', 'open', 'type', 'brief', 'click', 'media', 'power', 'avatar', 'camera', 'scroll', 'vision', 'volume', 'webcam', 'desktop', 'lock_pc', 'briefing', 'open_app', 'brightness', 'screenshot', 'user_choice', 'face_emotion', 'show_desktop', 'analyze_vision', 'capture_camera', 'capture_screen', 'take_screenshot'}
    if prefix in basic_prefixes:
        return True
    standard_prefixes = {'email', 'excel', 'search', 'process', 'spotify', 'youtube', 'schedule', 'whatsapp', 'pdf_reader', 'edge_search', 'read_screen', 'google_search', 'write_in_notepad'}
    if prefix in standard_prefixes:
        return var in ('premium', 'advanced', 'elite')
    return var in ('elite', 'advanced')

