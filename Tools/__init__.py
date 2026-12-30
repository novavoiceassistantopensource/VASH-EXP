'''
Tools/__init__.py - MJ Windows Tool Router (Lazy Loaded)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Optimized to prevent eager loading of heavy third-party packages at startup.
'''

import ctypes
import inspect
import threading
import logging
import importlib
import re
import os
log = logging.getLogger('MJ.Tools')
REGISTRY = [{'match': 'prefix', 'key': 'agent:', 'module_name': '.computer_agent', 'query': True}, {'match': 'prefix', 'key': 'computer_agent:', 'module_name': '.computer_agent', 'query': True}, {'match': 'exact', 'key': 'cancel_agent', 'module_name': '.computer_agent', 'query': False}, {'match': 'exact', 'key': 'show_desktop', 'module_name': '.desktop', 'query': False}, {'match': 'prefix', 'key': 'desktop:', 'module_name': '.desktop', 'query': True}, {'match': 'prefix', 'key': 'edge_search:', 'module_name': '.search', 'query': True}, {'match': 'prefix', 'key': 'search:', 'module_name': '.search', 'query': True}, {'match': 'prefix', 'key': 'google_search:', 'module_name': '.search', 'query': True}, {'match': 'exact', 'key': 'lock_pc', 'module_name': '.lock', 'query': False}, {'match': 'prefix', 'key': 'lock:', 'module_name': '.lock', 'query': True}, {'match': 'prefix', 'key': 'open_app:', 'module_name': '.app_open', 'query': True}, {'match': 'prefix', 'key': 'app:', 'module_name': '.app_open', 'query': True}, {'match': 'prefix', 'key': 'open:', 'module_name': '.app_open', 'query': True}, {'match': 'prefix', 'key': 'automation:', 'module_name': '.automation', 'query': True}, {'match': 'prefix', 'key': 'run_automation:', 'module_name': '.automation', 'query': True}, {'match': 'prefix', 'key': 'code_agent:', 'module_name': '.code_fix', 'query': True}, {'match': 'prefix', 'key': 'code_fix:', 'module_name': '.code_fix', 'query': True}, {'match': 'prefix', 'key': 'volume:', 'module_name': '.volume', 'query': True}, {'match': 'exact', 'key': 'take_screenshot', 'module_name': '.screenshot', 'query': False}, {'match': 'exact', 'key': 'screenshot', 'module_name': '.screenshot', 'query': False}, {'match': 'prefix', 'key': 'screenshot:', 'module_name': '.screenshot', 'query': True}, {'match': 'prefix', 'key': 'analyze_vision:', 'module_name': '.vision', 'query': True}, {'match': 'prefix', 'key': 'vision:', 'module_name': '.vision', 'query': True}, {'match': 'exact', 'key': 'capture_screen', 'module_name': '.vision', 'query': False, 'default_query': 'screen'}, {'match': 'exact', 'key': 'capture_camera', 'module_name': '.vision', 'query': False, 'default_query': 'camera'}, {'match': 'exact', 'key': 'camera', 'module_name': '.vision', 'query': False, 'default_query': 'camera'}, {'match': 'exact', 'key': 'webcam', 'module_name': '.vision', 'query': False, 'default_query': 'camera'}, {'match': 'exact', 'key': 'face_emotion', 'module_name': '.face_emotion', 'query': False}, {'match': 'prefix', 'key': 'face_emotion:', 'module_name': '.face_emotion', 'query': True}, {'match': 'prefix', 'key': 'file_op:', 'module_name': '.file_op', 'query': True}, {'match': 'prefix', 'key': 'spotify:', 'module_name': '.spotify', 'query': True}, {'match': 'exact', 'key': 'briefing', 'module_name': '.briefing', 'query': False}, {'match': 'prefix', 'key': 'briefing:', 'module_name': '.briefing', 'query': True}, {'match': 'exact', 'key': 'brief', 'module_name': '.briefing', 'query': False}, {'match': 'prefix', 'key': 'brief:', 'module_name': '.briefing', 'query': True}, {'match': 'prefix', 'key': 'reminder:', 'module_name': '.reminder', 'query': True}, {'match': 'prefix', 'key': 'research_report:', 'module_name': '.research_report', 'query': True}, {'match': 'prefix', 'key': 'brightness:', 'module_name': '.brightness', 'query': True}, {'match': 'prefix', 'key': 'power:', 'module_name': '.power', 'query': True}, {'match': 'prefix', 'key': 'process:', 'module_name': '.process', 'query': True}, {'match': 'prefix', 'key': 'network:', 'module_name': '.network', 'query': True}, {'match': 'prefix', 'key': 'media:', 'module_name': '.media', 'query': True}, {'match': 'prefix', 'key': 'type:', 'module_name': '.type', 'query': True}, {'match': 'prefix', 'key': 'schedule:', 'module_name': '.scheduler', 'query': True}, {'match': 'exact', 'key': 'whatsapp', 'module_name': '.whatsapp', 'query': False}, {'match': 'prefix', 'key': 'whatsapp:', 'module_name': '.whatsapp', 'query': True}, {'match': 'exact', 'key': 'click', 'module_name': '.click', 'query': False}, {'match': 'prefix', 'key': 'click:', 'module_name': '.click', 'query': True}, {'match': 'prefix', 'key': 'read_screen:', 'module_name': '.read_screen', 'query': True}, {'match': 'prefix', 'key': 'set_wallpaper:', 'module_name': '.set_wallpaper', 'query': True}, {'match': 'prefix', 'key': 'youtube:', 'module_name': '.youtube', 'query': True}, {'match': 'prefix', 'key': 'write_in_notepad:', 'module_name': '.write_in_notepad', 'query': True}, {'match': 'prefix', 'key': 'virus_scan:', 'module_name': '.virus_scan', 'query': True}, {'match': 'prefix', 'key': 'pdf_reader:', 'module_name': '.pdf_reader', 'query': True}, {'match': 'prefix', 'key': 'excel:', 'module_name': '.excel', 'query': True}, {'match': 'exact', 'key': 'email', 'module_name': '.email', 'query': False}, {'match': 'prefix', 'key': 'email:', 'module_name': '.email', 'query': True}, {'match': 'exact', 'key': 'gmail', 'module_name': '.email', 'query': False}, {'match': 'prefix', 'key': 'gmail:', 'module_name': '.email', 'query': True}, {'match': 'exact', 'key': 'inbox', 'module_name': '.email', 'query': False}, {'match': 'prefix', 'key': 'inbox:', 'module_name': '.email', 'query': True}, {'match': 'prefix', 'key': 'converter:', 'module_name': '.converter', 'query': True}, {'match': 'prefix', 'key': 'website_maker:', 'module_name': '.website_maker', 'query': True}, {'match': 'prefix', 'key': 'web_scraper:', 'module_name': '.web_scraper', 'query': True}, {'match': 'prefix', 'key': 'image_gen:', 'module_name': '.image_generator', 'query': True}, {'match': 'prefix', 'key': 'image_generator:', 'module_name': '.image_generator', 'query': True}, {'match': 'prefix', 'key': 'scroll:', 'module_name': '.scroll', 'query': True}, {'match': 'prefix', 'key': 'key:', 'module_name': '.press_key', 'query': True}, {'match': 'prefix', 'key': 'vscode:', 'module_name': '.vscode', 'query': True}, {'match': 'prefix', 'key': 'user_choice:', 'module_name': '.user_choice', 'query': True}, {'match': 'prefix', 'key': 'form_fill:', 'module_name': '.form_fill', 'query': True}, {'match': 'prefix', 'key': 'shop_assistant:', 'module_name': '.shop_assistant', 'query': True}, {'match': 'prefix', 'key': 'shop_analyze:', 'module_name': '.shop_analyze', 'query': True}, {'match': 'prefix', 'key': 'trade_info:', 'module_name': '.trade_info', 'query': True}, {'match': 'prefix', 'key': 'avatar:', 'module_name': '.avatar', 'query': True}, {'match': 'exact', 'key': 'vault:hide', 'module_name': '.vault', 'query': False}, {'match': 'exact', 'key': 'vault:show', 'module_name': '.vault', 'query': False}, {'match': 'exact', 'key': 'vault:status', 'module_name': '.vault', 'query': False}, {'match': 'exact', 'key': 'vault:change_pass', 'module_name': '.vault', 'query': False}, {'match': 'prefix', 'key': 'vault:', 'module_name': '.vault', 'query': True}, {'match': 'prefix', 'key': 'video_summary:', 'module_name': '.video_summary', 'query': True}, {'match': 'prefix', 'key': 'autoplay:', 'module_name': '.auto_play', 'query': True}, {'match': 'prefix', 'key': 'auto_play:', 'module_name': '.auto_play', 'query': True}, {'match': 'prefix', 'key': 'screen_monitor:', 'module_name': '.screen_monitor', 'query': True}]
TOOL_TAG = '[TOOL:'
TOOL_END = ']'
_running_tool_threads = set()
_lock = threading.Lock()

def _kill_thread(thread_id, exctype=SystemExit):
    if not inspect.isclass(exctype):
        return
    res = ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_long(thread_id), ctypes.py_object(exctype))
    if res == 0:
        return
    if res != 1:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(thread_id, None)

def cancel_running_tools():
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

def emit_progress(msg: str):
    '''Broadcasting tool progress updates to all active UI clients across all engines.'''

    log.info(f'Progress update: {msg}')
    try:
        import eleven as el
        if getattr(el, 'connected_clients', None):
            el.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
    except Exception:
        try:
            from Eleven import eleven as el
            if getattr(el, 'connected_clients', None):
                el.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
        except Exception:
            pass
    try:
        import mj
        if getattr(mj, 'connected_clients', None):
            mj.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
    except Exception:
        pass
    try:
        from MJ import mj as mj_build
        if getattr(mj_build, 'connected_clients', None):
            mj_build.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
    except Exception:
        pass
    try:
        from Nova import nova
        if getattr(nova, 'connected_clients', None):
            nova.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
            return
    except Exception:
        pass

def _get_module(entry):
    if 'module' in entry:
        return entry['module']
    return importlib.import_module(entry['module_name'], package=__package__)

def handle_tool(name: str) -> str:
    current_thread = threading.current_thread()
    with _lock:
        _running_tool_threads.add(current_thread.ident)
    raw, lower = name.strip(), name.strip().lower()
    if lower.startswith('google_form:'):
        args = raw[len('google_form:'):]
        if args.lower() in ('form_data', 'start', 'detect', ''):
            name = 'form_fill:detect'
        else:
            name = f'form_fill:{args}'
        raw, lower = name.strip(), name.strip().lower()
        log.info(f'Redirecting legacy tool to: {name}')
    agent_name = os.getenv('AGENT_NAME', 'MJ').strip().upper()
    variant = os.getenv(f'{agent_name}_VARIANT') or os.getenv('VARIANT') or 'elite'
    def is_tool_allowed(tool_name_str: str, agent: str, var: str) -> bool:
        t_lower = tool_name_str.strip().lower()
        prefix = t_lower.split(':')[0] if ':' in t_lower else t_lower
        var = var.strip().lower()
        if var not in ('base', 'premium', 'elite'):
            var = 'elite'
        basic_prefixes = {'key', 'click', 'media', 'power', 'camera', 'scroll', 'vision', 'volume', 'webcam', 'desktop', 'lock_pc', 'briefing', 'open_app', 'brightness', 'user_choice', 'show_desktop', 'analyze_vision', 'capture_camera', 'capture_screen', 'take_screenshot'}
        if prefix in basic_prefixes:
            return True
        standard_prefixes = {'email', 'process', 'spotify', 'schedule', 'whatsapp', 'edge_search', 'read_screen', 'write_in_notepad'}
        if prefix in standard_prefixes:
            return var in ('premium', 'elite')
        return var == 'elite'

    if not is_tool_allowed(name, agent_name, variant):
        with _lock:
            _running_tool_threads.discard(current_thread.ident)
        return 'Upgrade Required: Boss, ye feature aapke current plan mein available nahi hai. Please plan ko upgrade kijiye is feature ko unlock karne ke liye.'
    result = None
    for entry in REGISTRY:
        if entry['match'] == 'exact' and lower == entry['key']:
            mod = _get_module(entry)
            if entry['key'] not in ('briefing', 'briefing:', 'brief', 'brief:', 'avatar:'):
                tool_clean = entry['key'].replace(':', '').replace('_', ' ').title()
                emit_progress(f'[5%] Starting {tool_clean}...')
            default_q = entry.get('default_query', '')
            result = mod.run(default_q) if default_q else mod.run()
            break
        if entry['match'] != 'prefix':
            continue
        if not lower.startswith(entry['key']):
            continue
        mod = _get_module(entry)
        if entry['key'] not in ('briefing', 'briefing:', 'brief', 'brief:', 'avatar:'):
            tool_clean = entry['key'].replace(':', '').replace('_', ' ').title()
            emit_progress(f'[5%] Starting {tool_clean}...')
        query = raw[len(entry['key']):] if entry['query'] else ''
        result = mod.run(query) if entry['query'] else mod.run()
        break
    if result is None:
        result = f'Tool samajh nahi aaya: {name}'
    agent_name = os.getenv('AGENT_NAME', 'MJ').strip().lower()
    if agent_name == 'nova':
        result = re.sub('\\bBoss\\b', 'Sir', result)
        result = re.sub('\\bboss\\b', 'sir', result)
        replacements = [('\\brahi\\b', 'raha'), ('\\bdeti\\b', 'deta'), ('\\bkarti\\b', 'karta'), ('\\bkarungi\\b', 'karunga'), ('\\bbanaungi\\b', 'banaunga'), ('\\blagati\\b', 'lagata'), ('\\bdekhti\\b', 'dekhta'), ('\\bnikali\\b', 'nikala'), ('\\bbheji\\b', 'bheja'), ('\\bmili hain\\b', 'mile hain'), ('\\bmili\\b', 'mila'), ('\\bgayi hain\\b', 'gaye hain'), ('\\bgayi\\b', 'gaya'), ('\\baayi hain\\b', 'aaye hain'), ('\\baayi\\b', 'aaya'), ('\\bpayi\\b', 'paya'), ('\\bkholi\\b', 'khola'), ('\\bsunati\\b', 'sunata'), ('\\bbatati\\b', 'batata')]
        for pattern, repl in replacements:
            result = re.sub(pattern, repl, result)
    with _lock:
        _running_tool_threads.discard(current_thread.ident)
    return result

def is_silent(name: str) -> bool:
    lower = name.strip().lower()
    for entry in REGISTRY:
        if entry['match'] == 'exact' and lower == entry['key']:
            mod = _get_module(entry)
            return getattr(mod, 'IS_SILENT', True)
        if entry['match'] != 'prefix':
            continue
        if lower.startswith(entry['key']):
            mod = _get_module(entry)
            return getattr(mod, 'IS_SILENT', True)
    return True

def extract_tool(text: str):
    s = text.find(TOOL_TAG)
    if s == -1:
        return
    depth = 0
    for i in range(s, len(text)):
        char = text[i]
        if char == '[':
            depth += 1
        elif char == ']':
            depth -= 1
            if depth == 0:
                return text[s + len(TOOL_TAG):i].strip()

def extract_all_tools(text: str) -> list:
    tools = []
    pos = 0
    while True:
        s = text.find(TOOL_TAG, pos)
        if s == -1:
            break
        depth = 0
        found = False
        for i in range(s, len(text)):
            c = text[i]
            if c == '[':
                depth += 1
            else:
                if c != ']':
                    continue
                depth -= 1
                if depth != 0:
                    continue
            tool_name = text[s + len(TOOL_TAG):i].strip()
            if tool_name:
                tools.append(tool_name)
            pos = i + 1
            found = True
            break
        if not found:
            break
    return tools

def list_tools() -> None:
    print(f'\n{'────────────────────────────────────────────────'}')
    print(f'  MJ Tools - {len(REGISTRY)} registered')
    print(f'{'────────────────────────────────────────────────'}')
    for e in REGISTRY:
        mod = _get_module(e)
        silent = '🔇' if getattr(mod, 'IS_SILENT', True) else '🔊'
        q = '+query' if e['query'] else '      '
        print(f'  [{e['match']:6}]  {e['key']:<26} {q}  {silent}')
    print(f'{'────────────────────────────────────────────────'}\n')

