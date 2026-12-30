'''
core/memory/memory_manager.py — Thread-safe memory storage, history formatting, and user preferences.
'''

import os
import json
import time
import pathlib
import logging
from typing import (List, Dict, Any, Optional)
from shared.utils import safe_json_read, safe_json_write
from core.config import ROOT_DIR, get_user_data_dir
log = logging.getLogger('Core.Memory')
MEMORY_LIMIT = 100

def get_memory_file_path(product_name: str='MJ') -> pathlib.Path:
    '''Resolve active memory.json path.'''

    user_dir = get_user_data_dir(product_name)
    return user_dir / 'memory.json'

def read_memory(product_name: str='MJ') -> List[Dict[str, Any]]:
    '''Safely read memory messages array.'''

    p = get_memory_file_path(product_name)
    data = safe_json_read(p, default=[])
    if isinstance(data, list):
        return data
    return []

def save_memory(memory_list: List[Dict[str, Any]], product_name: str='MJ') -> bool:
    '''Safely write memory messages array, trimming to MEMORY_LIMIT.'''

    p = get_memory_file_path(product_name)
    if len(memory_list) > MEMORY_LIMIT:
        memory_list = memory_list[-MEMORY_LIMIT:]
    return safe_json_write(p, memory_list)

def append_memory_turn(role: str, content: str, product_name: str='MJ') -> bool:
    '''Appends a single turn to persistent memory.'''

    if not content or not content.strip():
        return False
    mem = read_memory(product_name)
    mem.append({'role': role, 'content': content.strip(), 'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')})
    return save_memory(mem, product_name)

def load_user_preferences_dict() -> Dict[str, Any]:
    '''Loads raw user preferences dictionary from user_preferences.json.'''

    try:
        path = os.path.join(os.path.expanduser('~'), 'user_preferences.json')
        if not os.path.exists(path):
            return {}
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def resolve_user_honorific(product_name: str='Nova') -> str:
    """Dynamically resolve respectful user honorific (Sir, Ma'am, Boss, Doctor, etc.)."""

    h = (os.getenv('HONORIFIC') or '').strip()
    if h:
        if h.lower() in ('male', 'sir', 'mr', 'mister', 'man'):
            return 'Sir'
        if h.lower() in ('female', "ma'am", 'madam', 'ms', 'mrs', 'woman'):
            return "Ma'am"
        return h
    prefs = load_user_preferences_dict()
    if (term := prefs.get('address_term') or prefs.get('honorific') or prefs.get('gender')):
        term_str = str(term).strip()
        if term_str.lower() in ('male', 'sir', 'mr', 'mister', 'man'):
            return 'Sir'
        if term_str.lower() in ('female', "ma'am", 'madam', 'ms', 'mrs', 'woman'):
            return "Ma'am"
        return term_str
    try:
        from core.config import PROFILE_PATH
        if PROFILE_PATH.exists():
            p_data = json.loads(PROFILE_PATH.read_text(encoding='utf-8'))
            if (term := p_data.get('honorific') or p_data.get('gender')):
                term_str = str(term).strip()
                if term_str.lower() in ('male', 'sir', 'mr', 'mister', 'man'):
                    return 'Sir'
                if term_str.lower() in ('female', "ma'am", 'madam', 'ms', 'mrs', 'woman'):
                    return "Ma'am"
                return term_str
    except Exception:
        pass
    user_name = (os.getenv('USER_NAME') or '').strip()
    if user_name and user_name.lower() not in ('boss', 'user', 'admin', 'commander'):
        return user_name
    return 'Sir' if product_name.upper() == 'NOVA' else 'Boss'

def get_formatted_chat_history(product_name: str='MJ', limit: int=10) -> str:
    '''Returns formatted recent chat history for system prompt injection.'''

    data = read_memory(product_name)
    if not data:
        return 'koi previous conversation nahi mili.'
    honorific = resolve_user_honorific(product_name)
    assistant_name = product_name.capitalize()
    lines = []
    for m in data[-limit:]:
        c = m.get('content', '').strip()
        if not c:
            continue
        r = honorific if m.get('role') == 'user' else assistant_name
        lines.append(f'{r}: {c}')
    if lines:
        return '\n'.join(lines)
    return 'koi previous conversation nahi mili.'

def load_user_preferences() -> str:
    '''Loads user preferences from standard location.'''

    try:
        p = load_user_preferences_dict()
        if not p:
            return ''
        return f'Address: {p.get('address_term', 'Sir')} | Honorific: {p.get('honorific', 'Sir')} | Language: {p.get('language', 'Hinglish')} | Style: {p.get('response_style', 'polite')} | Name: {p.get('user_name', 'Sir')}'
    except Exception:
        return ''

