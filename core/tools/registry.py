'''
core/tools/registry.py — Centralized Tool Registry for platform-wide and product-specific tools.
'''

import os
import re
import logging
import threading
import importlib
from typing import (Dict, List, Any, Optional)
from core.tools.base import ToolMeta
from core.tools.executor import (_running_tool_threads, _lock, emit_progress, is_tool_allowed_for_variant)
log = logging.getLogger('Core.Tools.Registry')
COMMON_TOOL_ENTRIES: List[Dict[str, Any]] = [{'match': 'prefix', 'key': 'agent:', 'module_name': 'core.tools.common.computer_agent', 'query': True}, {'match': 'prefix', 'key': 'computer_agent:', 'module_name': 'core.tools.common.computer_agent', 'query': True}, {'match': 'exact', 'key': 'cancel_agent', 'module_name': 'core.tools.common.computer_agent', 'query': False}, {'match': 'exact', 'key': 'show_desktop', 'module_name': 'core.tools.common.desktop', 'query': False}, {'match': 'prefix', 'key': 'desktop:', 'module_name': 'core.tools.common.desktop', 'query': True}, {'match': 'prefix', 'key': 'edge_search:', 'module_name': 'core.tools.common.search', 'query': True}, {'match': 'prefix', 'key': 'search:', 'module_name': 'core.tools.common.search', 'query': True}, {'match': 'prefix', 'key': 'google_search:', 'module_name': 'core.tools.common.search', 'query': True}, {'match': 'exact', 'key': 'lock_pc', 'module_name': 'core.tools.common.lock', 'query': False}, {'match': 'prefix', 'key': 'lock:', 'module_name': 'core.tools.common.lock', 'query': True}, {'match': 'prefix', 'key': 'open_app:', 'module_name': 'core.tools.common.app_open', 'query': True}, {'match': 'prefix', 'key': 'app:', 'module_name': 'core.tools.common.app_open', 'query': True}, {'match': 'prefix', 'key': 'open:', 'module_name': 'core.tools.common.app_open', 'query': True}, {'match': 'prefix', 'key': 'code_agent:', 'module_name': 'core.tools.common.code_fix', 'query': True}, {'match': 'prefix', 'key': 'code_fix:', 'module_name': 'core.tools.common.code_fix', 'query': True}, {'match': 'prefix', 'key': 'volume:', 'module_name': 'core.tools.common.volume', 'query': True}, {'match': 'exact', 'key': 'take_screenshot', 'module_name': 'core.tools.common.screenshot', 'query': False}, {'match': 'exact', 'key': 'screenshot', 'module_name': 'core.tools.common.screenshot', 'query': False}, {'match': 'prefix', 'key': 'screenshot:', 'module_name': 'core.tools.common.screenshot', 'query': True}, {'match': 'prefix', 'key': 'analyze_vision:', 'module_name': 'core.tools.common.vision', 'query': True}, {'match': 'prefix', 'key': 'vision:', 'module_name': 'core.tools.common.vision', 'query': True}, {'match': 'exact', 'key': 'capture_screen', 'module_name': 'core.tools.common.vision', 'query': False, 'default_query': 'screen'}, {'match': 'exact', 'key': 'capture_camera', 'module_name': 'core.tools.common.vision', 'query': False, 'default_query': 'camera'}, {'match': 'exact', 'key': 'camera', 'module_name': 'core.tools.common.vision', 'query': False, 'default_query': 'camera'}, {'match': 'exact', 'key': 'webcam', 'module_name': 'core.tools.common.vision', 'query': False, 'default_query': 'camera'}, {'match': 'prefix', 'key': 'file_op:', 'module_name': 'core.tools.common.file_op', 'query': True}, {'match': 'prefix', 'key': 'spotify:', 'module_name': 'core.tools.common.spotify', 'query': True}, {'match': 'exact', 'key': 'briefing', 'module_name': 'core.tools.common.briefing', 'query': False}, {'match': 'prefix', 'key': 'briefing:', 'module_name': 'core.tools.common.briefing', 'query': True}, {'match': 'exact', 'key': 'brief', 'module_name': 'core.tools.common.briefing', 'query': False}, {'match': 'prefix', 'key': 'brief:', 'module_name': 'core.tools.common.briefing', 'query': True}, {'match': 'prefix', 'key': 'reminder:', 'module_name': 'core.tools.common.reminder', 'query': True}, {'match': 'prefix', 'key': 'research_report:', 'module_name': 'core.tools.common.research_report', 'query': True}, {'match': 'prefix', 'key': 'brightness:', 'module_name': 'core.tools.common.brightness', 'query': True}, {'match': 'prefix', 'key': 'power:', 'module_name': 'core.tools.common.power', 'query': True}, {'match': 'prefix', 'key': 'process:', 'module_name': 'core.tools.common.process', 'query': True}, {'match': 'prefix', 'key': 'network:', 'module_name': 'core.tools.common.network', 'query': True}, {'match': 'prefix', 'key': 'media:', 'module_name': 'core.tools.common.media', 'query': True}, {'match': 'prefix', 'key': 'type:', 'module_name': 'core.tools.common.type', 'query': True}, {'match': 'prefix', 'key': 'type|', 'module_name': 'core.tools.common.type', 'query': True}, {'match': 'prefix', 'key': 'schedule:', 'module_name': 'core.tools.common.scheduler', 'query': True}, {'match': 'exact', 'key': 'whatsapp', 'module_name': 'core.tools.common.whatsapp', 'query': False}, {'match': 'prefix', 'key': 'whatsapp:', 'module_name': 'core.tools.common.whatsapp', 'query': True}, {'match': 'exact', 'key': 'click', 'module_name': 'core.tools.common.click', 'query': False}, {'match': 'prefix', 'key': 'click:', 'module_name': 'core.tools.common.click', 'query': True}, {'match': 'prefix', 'key': 'click|', 'module_name': 'core.tools.common.click', 'query': True}, {'match': 'exact', 'key': 'right_click', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'right'}, {'match': 'prefix', 'key': 'right_click:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'right|'}, {'match': 'prefix', 'key': 'right_click|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'right|'}, {'match': 'exact', 'key': 'rightclick', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'right'}, {'match': 'prefix', 'key': 'rightclick:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'right|'}, {'match': 'prefix', 'key': 'rightclick|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'right|'}, {'match': 'exact', 'key': 'double_click', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'double'}, {'match': 'prefix', 'key': 'double_click:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'double|'}, {'match': 'prefix', 'key': 'double_click|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'double|'}, {'match': 'exact', 'key': 'doubleclick', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'double'}, {'match': 'prefix', 'key': 'doubleclick:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'double|'}, {'match': 'prefix', 'key': 'doubleclick|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'double|'}, {'match': 'exact', 'key': 'mouse', 'module_name': 'core.tools.common.click', 'query': False}, {'match': 'prefix', 'key': 'mouse:', 'module_name': 'core.tools.common.click', 'query': True}, {'match': 'prefix', 'key': 'mouse|', 'module_name': 'core.tools.common.click', 'query': True}, {'match': 'exact', 'key': 'drag', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'drag'}, {'match': 'prefix', 'key': 'drag:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'drag|'}, {'match': 'prefix', 'key': 'drag|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'drag|'}, {'match': 'exact', 'key': 'mouse_drag', 'module_name': 'core.tools.common.click', 'query': False, 'default_query': 'drag'}, {'match': 'prefix', 'key': 'mouse_drag:', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'drag|'}, {'match': 'prefix', 'key': 'mouse_drag|', 'module_name': 'core.tools.common.click', 'query': True, 'query_prefix': 'drag|'}, {'match': 'prefix', 'key': 'read_screen:', 'module_name': 'core.tools.common.read_screen', 'query': True}, {'match': 'prefix', 'key': 'read_screen|', 'module_name': 'core.tools.common.read_screen', 'query': True}, {'match': 'exact', 'key': 'list_windows', 'module_name': 'core.tools.common.windows', 'query': False}, {'match': 'prefix', 'key': 'list_windows:', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'prefix', 'key': 'list_windows|', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'exact', 'key': 'active_windows', 'module_name': 'core.tools.common.windows', 'query': False}, {'match': 'prefix', 'key': 'active_windows:', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'prefix', 'key': 'active_windows|', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'exact', 'key': 'get_windows', 'module_name': 'core.tools.common.windows', 'query': False}, {'match': 'prefix', 'key': 'get_windows:', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'prefix', 'key': 'get_windows|', 'module_name': 'core.tools.common.windows', 'query': True}, {'match': 'prefix', 'key': 'set_wallpaper:', 'module_name': 'core.tools.common.set_wallpaper', 'query': True}, {'match': 'prefix', 'key': 'youtube:', 'module_name': 'core.tools.common.youtube', 'query': True}, {'match': 'prefix', 'key': 'write_in_notepad:', 'module_name': 'core.tools.common.write_in_notepad', 'query': True}, {'match': 'prefix', 'key': 'virus_scan:', 'module_name': 'core.tools.common.virus_scan', 'query': True}, {'match': 'prefix', 'key': 'pdf_reader:', 'module_name': 'core.tools.common.pdf_reader', 'query': True}, {'match': 'exact', 'key': 'email', 'module_name': 'core.tools.common.email', 'query': False}, {'match': 'prefix', 'key': 'email:', 'module_name': 'core.tools.common.email', 'query': True}, {'match': 'exact', 'key': 'gmail', 'module_name': 'core.tools.common.email', 'query': False}, {'match': 'prefix', 'key': 'gmail:', 'module_name': 'core.tools.common.email', 'query': True}, {'match': 'exact', 'key': 'inbox', 'module_name': 'core.tools.common.email', 'query': False}, {'match': 'prefix', 'key': 'inbox:', 'module_name': 'core.tools.common.email', 'query': True}, {'match': 'prefix', 'key': 'website_maker:', 'module_name': 'core.tools.common.website_maker', 'query': True}, {'match': 'prefix', 'key': 'web_scraper:', 'module_name': 'core.tools.common.web_scraper', 'query': True}, {'match': 'prefix', 'key': 'image_gen:', 'module_name': 'core.tools.common.image_generator', 'query': True}, {'match': 'prefix', 'key': 'image_generator:', 'module_name': 'core.tools.common.image_generator', 'query': True}, {'match': 'prefix', 'key': 'scroll:', 'module_name': 'core.tools.common.scroll', 'query': True}, {'match': 'prefix', 'key': 'scroll|', 'module_name': 'core.tools.common.scroll', 'query': True}, {'match': 'prefix', 'key': 'key:', 'module_name': 'core.tools.common.press_key', 'query': True}, {'match': 'prefix', 'key': 'key|', 'module_name': 'core.tools.common.press_key', 'query': True}, {'match': 'prefix', 'key': 'press_key:', 'module_name': 'core.tools.common.press_key', 'query': True}, {'match': 'prefix', 'key': 'press_key|', 'module_name': 'core.tools.common.press_key', 'query': True}, {'match': 'prefix', 'key': 'vscode:', 'module_name': 'core.tools.common.vscode', 'query': True}, {'match': 'prefix', 'key': 'user_choice:', 'module_name': 'core.tools.common.user_choice', 'query': True}, {'match': 'prefix', 'key': 'form_fill:', 'module_name': 'core.tools.common.form_fill', 'query': True}, {'match': 'prefix', 'key': 'shop_assistant:', 'module_name': 'core.tools.common.shop_assistant', 'query': True}, {'match': 'prefix', 'key': 'shop_analyze:', 'module_name': 'core.tools.common.shop_analyze', 'query': True}, {'match': 'prefix', 'key': 'trade_info:', 'module_name': 'core.tools.common.trade_info', 'query': True}, {'match': 'exact', 'key': 'vault:hide', 'module_name': 'core.tools.common.vault', 'query': False}, {'match': 'exact', 'key': 'vault:show', 'module_name': 'core.tools.common.vault', 'query': False}, {'match': 'exact', 'key': 'vault:status', 'module_name': 'core.tools.common.vault', 'query': False}, {'match': 'exact', 'key': 'vault:change_pass', 'module_name': 'core.tools.common.vault', 'query': False}, {'match': 'prefix', 'key': 'vault:', 'module_name': 'core.tools.common.vault', 'query': True}, {'match': 'prefix', 'key': 'video_summary:', 'module_name': 'core.tools.common.video_summary', 'query': True}, {'match': 'prefix', 'key': 'autoplay:', 'module_name': 'core.tools.common.auto_play', 'query': True}, {'match': 'prefix', 'key': 'auto_play:', 'module_name': 'core.tools.common.auto_play', 'query': True}, {'match': 'prefix', 'key': 'screen_monitor:', 'module_name': 'core.tools.common.screen_monitor', 'query': True}]

class ToolRegistry:
    '''
    Central registry that loads common tools and merges product-specific tools.
    '''

    _registered_tools: List[Dict[str, Any]] = list(COMMON_TOOL_ENTRIES)
    _active_product: str = 'MJ'
    @classmethod
    def register_tool(cls, match_type: str, key: str, module_name: str, query: bool=True):
        cls._registered_tools.append({'match': match_type, 'key': key, 'module_name': module_name, 'query': query})

    @classmethod
    def load_for(cls, product_name: str='MJ') -> List[Dict[str, Any]]:
        cls._active_product = product_name.upper()
        tools = list(COMMON_TOOL_ENTRIES)
        if cls._active_product == 'MJ':
            tools.append({'match': 'prefix', 'key': 'automation:', 'module_name': 'products.mj.tools.automation', 'query': True})
            tools.append({'match': 'prefix', 'key': 'run_automation:', 'module_name': 'products.mj.tools.automation', 'query': True})
        elif cls._active_product == 'ELEVEN':
            tools.append({'match': 'prefix', 'key': 'avatar:', 'module_name': 'products.eleven.tools.avatar', 'query': True})
            tools.append({'match': 'exact', 'key': 'face_emotion', 'module_name': 'products.eleven.tools.face_emotion', 'query': False})
            tools.append({'match': 'prefix', 'key': 'face_emotion:', 'module_name': 'products.eleven.tools.face_emotion', 'query': True})
        cls._registered_tools = tools
        return tools

    @classmethod
    def handle_tool(cls, name: str) -> str:
        '''Route tool tag string to appropriate module.'''

        current_thread = threading.current_thread()
        with _lock:
            _running_tool_threads.add(current_thread.ident)
        try:
            raw = name.strip()
            if raw.startswith('[') and raw.endswith(']'):
                inner = raw[1:-1].strip()
                if inner.lower().startswith('tool:'):
                    raw = inner[5:].strip()
                elif inner.lower().startswith('tool :'):
                    raw = inner[6:].strip()
            lower = raw.lower()
            if lower.startswith('google_form:'):
                args = raw[len('google_form:'):].strip()
                name = 'form_fill:detect' if args.lower() in ('form_data', 'start', 'detect', '') else f'form_fill:{args}'
                raw, lower = name.strip(), name.strip().lower()
            variant = os.getenv(f'{cls._active_product}_VARIANT') or os.getenv('VARIANT') or 'elite'
            if not is_tool_allowed_for_variant(raw, variant):
                with _lock:
                    _running_tool_threads.discard(current_thread.ident)
                return 'Upgrade Required: Boss, ye feature aapke current plan mein available nahi hai. Please upgrade your plan.'
        finally:
            with _lock:
                _running_tool_threads.discard(current_thread.ident)
        try:
            result = None
            for entry in cls._registered_tools:
                if entry['match'] == 'exact' and lower == entry['key']:
                    mod = importlib.import_module(entry['module_name'])
                    if entry['key'] not in ('briefing', 'briefing:', 'brief', 'brief:', 'avatar:', 'face_emotion'):
                        clean_name = entry['key'].replace(':', '').replace('_', ' ').title()
                    default_q = entry.get('default_query', '')
                    result = mod.run(default_q) if default_q and hasattr(mod, 'run') else mod.run() if hasattr(mod, 'run') else mod.execute()
                    break
                if entry['match'] != 'prefix':
                    continue
                if not lower.startswith(entry['key']):
                    continue
                mod = importlib.import_module(entry['module_name'])
                if entry['key'] not in ('briefing', 'briefing:', 'brief', 'brief:', 'avatar:', 'face_emotion'):
                    clean_name = entry['key'].replace(':', '').replace('_', ' ').title()
                    emit_progress(f'Starting {clean_name}...')
                query = raw[len(entry['key']):].strip() if entry['query'] else ''
                if query.startswith(':') or query.startswith('|'):
                    query = query[1:].strip()
                if entry.get('query_prefix') and not query.lower().startswith(entry['query_prefix'].lower()):
                    query = entry['query_prefix'] + query
                result = mod.run(query) if entry['query'] and hasattr(mod, 'run') else mod.run() if hasattr(mod, 'run') else mod.execute(query) if hasattr(mod, 'execute') else None
                break
            if result is None:
                try:
                    clean_key = lower.split(':')[0]
                    legacy_mod = importlib.import_module(f'Tools.{clean_key}')
                    query = raw.split(':', 1)[1].strip() if ':' in raw else ''
                    result = legacy_mod.run(query) if hasattr(legacy_mod, 'run') else f'Tool {name} executed.'
                except Exception:
                    result = f'Tool samajh nahi aaya: {name}'
            if cls._active_product == 'NOVA' and isinstance(result, str):
                result = re.sub('\\bBoss\\b', 'Sir', result)
                result = re.sub('\\bboss\\b', 'sir', result)
        finally:
            with _lock:
                _running_tool_threads.discard(current_thread.ident)
        return str(result) if result is not None else ''


