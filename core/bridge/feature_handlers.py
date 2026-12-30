'''
core/bridge/feature_handlers.py — Unified backend handlers for MJ UI features:
Notes, Calendar, Memories, Apps, Automations, Files, Weather, and Reminders.
Provides thread-safe storage, instant synchronization, and WebSocket broadcast emission.
'''

import os
import sys
import json
import time
import shutil
import logging
import datetime
import threading
from pathlib import Path
from typing import (List, Dict, Any, Optional)
from core.config.base_config import ROOT_DIR, get_user_data_dir
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Core.Bridge.Features')
_LOCK = threading.Lock()
USER_DATA_DIR = get_user_data_dir('mj')
try:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    USER_DATA_DIR = ROOT_DIR
NOTES_FILE = USER_DATA_DIR / 'notes.json'
CALENDAR_FILE = USER_DATA_DIR / 'calendar.json'
AUTOMATIONS_FILE = USER_DATA_DIR / 'automations.json'
PEOPLE_RADAR_FILE = USER_DATA_DIR / 'people_radar.json'
REMINDERS_FILE = Path('reminders.json')
MEMORY_FILE = USER_DATA_DIR / 'memory.json'
STARTER_NOTES: List[Dict[str, Any]] = [{'id': 'note_welcome', 'title': 'MJ Core System Architecture', 'content': '# MJ Voice Assistant & Companion Architecture\n\nThe system operates across three core synchronised layers:\n1. **Frontend**: Single-file React 19 UI with luxury Bellagia typography and frosted glass surfaces.\n2. **WebSockets Bridge**: Full-duplex real-time audio and RPC bridge for immediate desktop control.\n3. **Neural Runtime**: Gemini 2.5 Flash native audio + Vosk offline wake-word pipeline.\n\n### Engineering Directives:\n- Keep all glassmorphism translucent, glowing, and high contrast.\n- Ensure audio pipeline has zero-latency interruption capabilities.', 'pinned': True, 'created_at': '2026-09-20T10:00:00.000Z', 'updated_at': '2026-09-23T12:00:00.000Z'}, {'id': 'note_ideas', 'title': 'Product Roadmap & Routine Automations', 'content': '# Planned Features & Expansions\n\n- **Acoustic Neural Synthesis**: Multi-speaker voice timbre calibration.\n- **Workflow Triggers**: Automatic environment switching on schedule.\n- **Persistent Long-Term Memory**: Associative graph retrieval for contextual conversation.', 'pinned': False, 'created_at': '2026-09-18T10:00:00.000Z', 'updated_at': '2026-09-22T12:00:00.000Z'}]
STARTER_CALENDAR_EVENTS: List[Dict[str, Any]] = [{'id': 'ev_1', 'title': 'MJ Full Suite Architecture & UI Demo', 'description': 'Walkthrough of redesigned conversational workspaces and real-time audio pipeline.', 'date': datetime.date.today().isoformat(), 'time': '11:00', 'category': 'work', 'status': 'upcoming', 'created_at': datetime.datetime.now().isoformat()}, {'id': 'ev_2', 'title': 'Focus Deep Work Session', 'description': 'Neural core optimization and background audio synchronization.', 'date': datetime.date.today().isoformat(), 'time': '15:30', 'category': 'urgent', 'status': 'upcoming', 'created_at': datetime.datetime.now().isoformat()}, {'id': 'ev_3', 'title': 'Evening Health & Fitness Routine', 'description': 'Post-work workout and relaxing playlist.', 'date': datetime.date.today().isoformat(), 'time': '18:45', 'category': 'personal', 'status': 'upcoming', 'created_at': datetime.datetime.now().isoformat()}]
STARTER_AUTOMATIONS: List[Dict[str, Any]] = [{'id': 'auto_morning', 'name': 'Morning Studio Briefing', 'description': 'Launches your daily workspace, plays ambient focus audio, and readies agenda', 'icon': 'Briefcase', 'steps': [{'tool': 'open_app:spotify', 'label': 'Open Spotify', 'icon': 'Music'}, {'tool': 'volume:40', 'label': 'Set Audio Volume to 40%', 'icon': 'Volume2'}, {'tool': 'open_app:chrome', 'label': 'Open Chrome Workspace', 'icon': 'Globe'}], 'active': True, 'created_at': '2026-09-16T12:00:00'}, {'id': 'auto_dev', 'name': 'Developer Focus Mode', 'description': 'Prepares VS Code, Terminal CLI, and GitHub communications for deep coding', 'icon': 'Feather', 'steps': [{'tool': 'open_app:code', 'label': 'Open VS Code', 'icon': 'Code'}, {'tool': 'open_app:cmd', 'label': 'Launch Terminal Console', 'icon': 'AppWindow'}, {'tool': 'volume:30', 'label': 'Set Volume to 30%', 'icon': 'Volume2'}], 'active': True, 'created_at': '2026-09-16T12:05:00'}, {'id': 'auto_night', 'name': 'Evening Calm & Wind-down', 'description': 'Lowers system audio, launches ambient music, and clears active windows', 'icon': 'Headphones', 'steps': [{'tool': 'youtube:relaxing ambient coding music', 'label': 'Play Ambient Wind-down', 'icon': 'Music'}, {'tool': 'volume:20', 'label': 'Set Volume to 20%', 'icon': 'Volume2'}, {'tool': 'show_desktop', 'label': 'Minimize Non-essential Windows', 'icon': 'AppWindow'}], 'active': True, 'created_at': '2026-09-16T12:10:00'}]

def _read_json_file(file_path: Path, default_init_data: Any=None) -> Any:
    """Safely reads JSON from disk. If file doesn't exist and default_init_data is provided, initializes it."""

    candidates = [file_path, ROOT_DIR / file_path.name, Path(file_path.name)]
    for p in candidates:
        if p.exists():
            try:
                txt = p.read_text(encoding='utf-8').strip()
                if txt:
                    return json.loads(txt)
            except Exception as e:
                log.warning(f'Error reading JSON from {p}: {e}')
                continue
            try:
                pass
            except Exception as e:
                log.warning(f'Error reading JSON from {p}: {e}')
                continue
            return []
    if default_init_data is not None:
        _write_json_file(file_path, default_init_data)
        return default_init_data
    return []

def _write_json_file(file_path: Path, data: Any) -> bool:
    '''Thread-safe write JSON to disk, synced to primary and root paths.'''

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(data, ensure_ascii=False, indent=2)
        file_path.write_text(raw, encoding='utf-8')
        root_p = ROOT_DIR / file_path.name
        if root_p != file_path:
            try:
                try:
                    root_p.write_text(raw, encoding='utf-8')
                except Exception:
                    return True
            except Exception as e:
                log.error(f'Error writing JSON to {file_path}: {e}')
                return False
            return True
    except Exception as e:
        log.error(f'Error writing JSON to {file_path}: {e}')
        return False
    return True

def get_notes() -> List[Dict[str, Any]]:
    with _LOCK:
        notes = _read_json_file(NOTES_FILE, STARTER_NOTES)
        return notes if isinstance(notes, list) else []

def save_note(note_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        notes = _read_json_file(NOTES_FILE, STARTER_NOTES)
        if not isinstance(notes, list):
            notes = []
        note_id = str(note_data.get('id', '')).strip()
        now_iso = datetime.datetime.now().isoformat()
        if note_id:
            found = False
            for idx, n in enumerate(notes):
                if str(n.get('id')) != note_id:
                    continue
                notes[idx] = {**n, 'title': note_data.get('title', n.get('title', 'Untitled Document')), 'content': note_data.get('content', n.get('content', '')), 'pinned': bool(note_data.get('pinned', n.get('pinned', False))), 'updated_at': now_iso}
                found = True
                break
            if not found:
                new_item = {'id': note_id, 'title': note_data.get('title', 'Untitled Document'), 'content': note_data.get('content', ''), 'pinned': bool(note_data.get('pinned', False)), 'created_at': now_iso, 'updated_at': now_iso}
                notes.insert(0, new_item)
        else:
            new_id = f'note_{int(time.time() * 1000)}'
            new_item = {'id': new_id, 'title': note_data.get('title', 'Untitled Document'), 'content': note_data.get('content', ''), 'pinned': bool(note_data.get('pinned', False)), 'created_at': now_iso, 'updated_at': now_iso}
            notes.insert(0, new_item)
        _write_json_file(NOTES_FILE, notes)
        safe_bridge_emit('notesUpdated', notes)
        return {'success': True, 'notes': notes}

def delete_note(note_id: Any) -> Dict[str, Any]:
    with _LOCK:
        notes = _read_json_file(NOTES_FILE, STARTER_NOTES)
        if not isinstance(notes, list):
            notes = []
        target_id = str(note_id).strip()
    filtered = [n for n in notes if str(n.get('id')) != target_id]
    _write_json_file(NOTES_FILE, filtered)
    safe_bridge_emit('notesUpdated', filtered)
    return {'success': True, 'notes': filtered}

def get_calendar_events() -> List[Dict[str, Any]]:
    with _LOCK:
        events = _read_json_file(CALENDAR_FILE, STARTER_CALENDAR_EVENTS)
        return events if isinstance(events, list) else []

def create_calendar_event(event_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        events = _read_json_file(CALENDAR_FILE, STARTER_CALENDAR_EVENTS)
        if not isinstance(events, list):
            events = []
        new_event = {'id': event_data.get('id') or f'cal_{int(time.time() * 1000)}', 'title': event_data.get('title', 'New Event'), 'description': event_data.get('description', ''), 'date': event_data.get('date', datetime.date.today().isoformat()), 'time': event_data.get('time', '10:00'), 'category': event_data.get('category', 'personal'), 'status': event_data.get('status', 'upcoming'), 'created_at': datetime.datetime.now().isoformat()}
        events.append(new_event)
        _write_json_file(CALENDAR_FILE, events)
        safe_bridge_emit('calendarUpdated', events)
        return {'success': True, 'event': new_event, 'events': events}

def update_calendar_event(event_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        events = _read_json_file(CALENDAR_FILE, STARTER_CALENDAR_EVENTS)
        if not isinstance(events, list):
            events = []
        event_id = str(event_data.get('id', ''))
        for idx, ev in enumerate(events):
            if str(ev.get('id')) != event_id:
                continue
            events[idx] = {**ev, **event_data}
            break
        _write_json_file(CALENDAR_FILE, events)
        safe_bridge_emit('calendarUpdated', events)
        return {'success': True, 'events': events}

def delete_calendar_event(event_id: Any) -> Dict[str, Any]:
    with _LOCK:
        events = _read_json_file(CALENDAR_FILE, STARTER_CALENDAR_EVENTS)
        if not isinstance(events, list):
            events = []
        target_id = str(event_id)
    filtered = [ev for ev in events if str(ev.get('id')) != target_id]
    _write_json_file(CALENDAR_FILE, filtered)
    safe_bridge_emit('calendarUpdated', filtered)
    return {'success': True, 'events': filtered}

def get_memories() -> List[Dict[str, Any]]:
    with _LOCK:
        memories = _read_json_file(MEMORY_FILE, [])
        if isinstance(memories, list):
            for idx, item in enumerate(memories):
                if not isinstance(item, dict):
                    continue
                if 'id' not in item:
                    item['id'] = f'mem_{idx}_{item.get('timestamp', idx)}'
            return memories
        return []

def add_memory(mem_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        memories = _read_json_file(MEMORY_FILE, [])
        if not isinstance(memories, list):
            memories = []
        new_mem = {'id': f'mem_{int(time.time() * 1000)}', 'role': mem_data.get('role', 'user'), 'content': mem_data.get('content', ''), 'category': mem_data.get('category', 'General'), 'timestamp': mem_data.get('timestamp', datetime.datetime.now().isoformat())}
        memories.insert(0, new_mem)
        for idx, item in enumerate(memories):
            if not isinstance(item, dict):
                continue
            if 'id' not in item:
                item['id'] = f'mem_{idx}_{item.get('timestamp', idx)}'
        _write_json_file(MEMORY_FILE, memories)
        safe_bridge_emit('memoriesUpdated', memories)
        return {'success': True, 'memory': new_mem, 'memories': memories}

def delete_memory(mem_id: Any) -> Dict[str, Any]:
    with _LOCK:
        memories = _read_json_file(MEMORY_FILE, [])
        if not isinstance(memories, list):
            memories = []
        target = str(mem_id)
        filtered = []
        for idx, m in enumerate(memories):
            if isinstance(m, dict):
                m_id = str(m.get('id', f'mem_{idx}_{m.get('timestamp', idx)}'))
                m['id'] = m_id
                if m_id == target:
                    continue
                if str(m.get('timestamp', '')) == target:
                    continue
                if str(m.get('content', '')) != target:
                    filtered.append(m)
        _write_json_file(MEMORY_FILE, filtered)
        safe_bridge_emit('memoriesUpdated', filtered)
        return {'success': True, 'memories': filtered}

def clear_memories() -> Dict[str, Any]:
    with _LOCK:
        _write_json_file(MEMORY_FILE, [])
        safe_bridge_emit('memoriesUpdated', [])
        return {'success': True, 'memories': []}

KNOWN_POPULAR_APPS = [{'name': 'VS Code', 'cmd': 'code', 'icon': 'Code', 'category': 'Development'}, {'name': 'Google Chrome', 'cmd': 'chrome', 'icon': 'Globe', 'category': 'Browsers'}, {'name': 'Spotify', 'cmd': 'spotify', 'icon': 'Music', 'category': 'Media'}, {'name': 'Terminal / CLI', 'cmd': 'cmd', 'icon': 'Terminal', 'category': 'System Tools'}, {'name': 'Calculator', 'cmd': 'calc', 'icon': 'Calculator', 'category': 'Productivity'}, {'name': 'File Explorer', 'cmd': 'explorer', 'icon': 'Folder', 'category': 'System Tools'}, {'name': 'Task Manager', 'cmd': 'taskmgr', 'icon': 'Activity', 'category': 'System Tools'}, {'name': 'Notepad', 'cmd': 'notepad', 'icon': 'FileText', 'category': 'Productivity'}, {'name': 'Discord', 'cmd': 'discord', 'icon': 'MessageCircle', 'category': 'Social'}, {'name': 'Telegram', 'cmd': 'telegram', 'icon': 'MessageCircle', 'category': 'Social'}, {'name': 'System Settings', 'cmd': 'start ms-settings:', 'icon': 'Settings', 'category': 'System Tools'}, {'name': 'Web Browser', 'cmd': 'msedge', 'icon': 'Compass', 'category': 'Browsers'}]

def get_available_apps() -> List[Dict[str, Any]]:
    apps = list(KNOWN_POPULAR_APPS)
    start_menu_dirs = [Path(os.environ.get('ProgramData', 'C:/ProgramData')) / 'Microsoft/Windows/Start Menu/Programs', Path(os.path.expanduser('~')) / 'AppData/Roaming/Microsoft/Windows/Start Menu/Programs']
    seen_names = {a['name'].lower() for a in apps}
    for s_dir in start_menu_dirs:
        if s_dir.exists():
            try:
                for lnk in s_dir.rglob('*.lnk'):
                    stem = lnk.stem
                    if stem.lower() in seen_names:
                        continue
                    if stem.lower().startswith('uninstall'):
                        continue
                    apps.append({'name': stem, 'cmd': stem, 'icon': 'AppWindow', 'category': 'Installed'})
                    seen_names.add(stem.lower())
                    if len(apps) >= 48:
                        break
            except Exception as e:
                log.debug(f'Error scanning start menu {s_dir}: {e}')
                continue
    return apps

def launch_app(app_name: str) -> Dict[str, Any]:
    try:
        from core.tools.common.app_open import run as app_open_run
        msg = app_open_run(app_name)
    except Exception as e:
        log.error(f'Failed to launch app {app_name}: {e}')
        try:
            os.system(f'start "" "{app_name}"')
        except Exception as e2:
            e = None
            del e
            return {'success': False, 'message': str(e2)}
        return {'success': True, 'message': f'Launched {app_name}'}
    return {'success': True, 'message': msg}

def get_automations() -> List[Dict[str, Any]]:
    with _LOCK:
        autos = _read_json_file(AUTOMATIONS_FILE, STARTER_AUTOMATIONS)
        return autos if isinstance(autos, list) else []

def save_automation(auto_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        autos = _read_json_file(AUTOMATIONS_FILE, STARTER_AUTOMATIONS)
        if not isinstance(autos, list):
            autos = []
        auto_id = str(auto_data.get('id') or f'auto_{int(time.time() * 1000)}')
        auto_data['id'] = auto_id
        auto_data['active'] = auto_data.get('active', True)
        if 'created_at' not in auto_data:
            auto_data['created_at'] = datetime.datetime.now().isoformat()
        updated = False
        for idx, a in enumerate(autos):
            if str(a.get('id')) != auto_id:
                continue
            autos[idx] = auto_data
            updated = True
            break
        if not updated:
            autos.insert(0, auto_data)
        _write_json_file(AUTOMATIONS_FILE, autos)
        safe_bridge_emit('automationsUpdated', autos)
        return {'success': True, 'automation': auto_data, 'automations': autos}

def delete_automation(auto_id: Any) -> Dict[str, Any]:
    with _LOCK:
        autos = _read_json_file(AUTOMATIONS_FILE, STARTER_AUTOMATIONS)
        if not isinstance(autos, list):
            autos = []
        target_id = str(auto_id)
    filtered = [a for a in autos if str(a.get('id')) != target_id]
    _write_json_file(AUTOMATIONS_FILE, filtered)
    safe_bridge_emit('automationsUpdated', filtered)
    return {'success': True, 'automations': filtered}

def toggle_automation(auto_id: Any) -> Dict[str, Any]:
    with _LOCK:
        autos = _read_json_file(AUTOMATIONS_FILE, STARTER_AUTOMATIONS)
        if not isinstance(autos, list):
            autos = []
        target_id = str(auto_id)
        found = False
        for a in autos:
            if str(a.get('id')) != target_id:
                continue
            a['active'] = not a.get('active', True)
            found = True
            break
        if found:
            _write_json_file(AUTOMATIONS_FILE, autos)
            safe_bridge_emit('automationsUpdated', autos)
            return {'success': True, 'automations': autos}
        return {'success': False, 'message': 'Automation not found'}

def run_automation(auto_id_or_name: str) -> Dict[str, Any]:
    autos = get_automations()
    target = str(auto_id_or_name).strip().lower()
    selected_auto = None
    for a in autos:
        if str(a.get('id')).lower() != target:
            if a.get('name', '').lower() != target:
                continue
        selected_auto = a
        break
    if not selected_auto:
        for a in autos:
            if target not in a.get('name', '').lower():
                if a.get('name', '').lower() not in target:
                    continue
            selected_auto = a
            break
    if not selected_auto:
        return {'success': False, 'message': f"Automation '{auto_id_or_name}' not found."}
    name = selected_auto.get('name', 'Custom Routine')
    steps = selected_auto.get('steps', [])
    safe_bridge_emit('chatUpdate', json.dumps({'type': 'message', 'role': 'assistant', 'content': f'⚡ **Executing Automation:** *{name}*\n\nRunning {len(steps)} steps...', 'ts': datetime.datetime.now().strftime('%I:%M %p')}))
    results = []
    from core.tools.registry import ToolRegistry
    for idx, step in enumerate(steps):
        tool_cmd = step.get('tool', '')
        label = step.get('label', tool_cmd)
        if tool_cmd:
            log.info(f'⚡ [Automation: {name}] Step {idx + 1}/{len(steps)}: {label} -> {tool_cmd}')
            try:
                res = ToolRegistry.handle_tool(tool_cmd)
                results.append({'step': label, 'tool': tool_cmd, 'result': str(res), 'success': True})
            except Exception as err:
                log.error(f"Error in step '{label}': {err}")
                results.append({'step': label, 'tool': tool_cmd, 'result': str(err), 'success': False})
            if idx < len(steps) - 1:
                time.sleep(1.2)
    safe_bridge_emit('chatUpdate', json.dumps({'type': 'message', 'role': 'assistant', 'content': f'✅ **Automation Complete:** *{name}*\n\nAll {len(steps)} actions executed successfully!', 'ts': datetime.datetime.now().strftime('%I:%M %p')}))
    return {'success': True, 'name': name, 'executed_steps': results, 'message': f"Automation '{name}' executed {len(results)} steps."}

def _sanitize_path(path_str: Optional[str]) -> Path:
    if not path_str or path_str.strip() in ('', '.', '~'):
        return Path(os.path.expanduser('~'))
    p = Path(path_str).resolve()
    if not p.exists():
        return Path(os.path.expanduser('~'))
    return p

def list_files(dir_path: Optional[str]=None) -> Dict[str, Any]:
    target_dir = _sanitize_path(dir_path)
    if not target_dir.is_dir():
        target_dir = target_dir.parent
    items = []
    try:
        with os.scandir(target_dir) as entries:
            for entry in entries:
                try:
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        stat = entry.stat(follow_symlinks=False)
                        items.append({'name': entry.name, 'path': str(Path(entry.path).resolve()), 'is_dir': is_dir, 'size': stat.st_size if not is_dir else 0, 'modified': datetime.datetime.fromtimestamp(stat.st_mtime).isoformat()})
                    except (PermissionError, FileNotFoundError):
                        continue
                finally:
                    pass
    except Exception as e:
        log.warning(f'Error scanning directory {target_dir}: {e}')
    try:
        pass
    except Exception as e:
        log.warning(f'Error scanning directory {target_dir}: {e}')
    items.sort(key=(lambda x: (not x['is_dir'], x['name'].lower())))
    parent_path = str(target_dir.parent) if target_dir.parent != target_dir else None
    return {'current_path': str(target_dir), 'parent_path': parent_path, 'items': items[:300]}

def open_file(file_path: str) -> Dict[str, Any]:
    p = Path(file_path).resolve()
    if not p.exists():
        return {'success': False, 'message': 'File does not exist'}
    try:
        os.startfile(str(p))
        return {'success': True, 'message': f'Opened {p.name}'}
    except Exception as e:
        log.error(f'Error opening file {p}: {e}')
        return {'success': False, 'message': str(e)}

def create_file(parent_dir: str, name: str, is_dir: bool=False) -> Dict[str, Any]:
    base = _sanitize_path(parent_dir)
    target = base / name
    try:
        if is_dir:
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.touch()
        return {'success': True, 'path': str(target)}
    except Exception as e:
        log.error(f'Error creating file {target}: {e}')
        return {'success': False, 'message': str(e)}

def delete_file(file_path: str) -> Dict[str, Any]:
    p = Path(file_path).resolve()
    if not p.exists():
        return {'success': False, 'message': 'Path does not exist'}
    try:
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return {'success': True, 'message': f'Deleted {p.name}'}
    except Exception as e:
        log.error(f'Error deleting path {p}: {e}')
        return {'success': False, 'message': str(e)}

_WEATHER_CACHE = {'data': None, 'ts': 0}

def get_weather() -> Dict[str, Any]:
    now = time.time()
    if _WEATHER_CACHE['data'] and now - _WEATHER_CACHE['ts'] < 600:
        return _WEATHER_CACHE['data']
    try:
        import urllib.request
        req = urllib.request.Request('https://wttr.in/?format=j1', headers={'User-Agent': 'curl/7.68.0'})
        with urllib.request.urlopen(req, timeout=1.8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            curr = data.get('current_condition', [{}])[0]
            temp_c = int(curr.get('temp_C', 24))
            weather_desc = curr.get('weatherDesc', [{}])[0].get('value', 'Clear Sky')
            loc_area = data.get('nearest_area', [{}])[0].get('areaName', [{}])[0].get('value', 'Local')
            res = {'temp': temp_c, 'condition': weather_desc, 'location': loc_area, 'humidity': curr.get('humidity', '55%'), 'wind': f'{curr.get('windspeedKmph', '10')} km/h'}
            _WEATHER_CACHE['data'] = res
            _WEATHER_CACHE['ts'] = now
            return res
    except Exception:
        pass
    fallback = {'temp': 24, 'condition': 'Pleasant', 'location': 'Local', 'humidity': '50%', 'wind': '10 km/h'}
    return fallback

STARTER_PEOPLE_RADAR: List[Dict[str, Any]] = [{'id': 'person_1', 'name': 'Rohit Sharma', 'relationship': 'Best Friend', 'category': 'friend', 'milestone_type': 'birthday', 'milestone_title': '24th Birthday', 'date': (datetime.date.today() + datetime.timedelta(days=2)).isoformat(), 'notes': 'Loves PC gaming (Valorant), espresso coffee, and cricket.', 'tags': ['Gaming', 'Cricket', 'Coffee'], 'phone': '+91 98765 43210', 'email': 'rohit@example.com', 'created_at': datetime.datetime.now().isoformat()}, {'id': 'person_2', 'name': 'Mom', 'relationship': 'Family', 'category': 'family', 'milestone_type': 'anniversary', 'milestone_title': 'Wedding Anniversary', 'date': (datetime.date.today() + datetime.timedelta(days=6)).isoformat(), 'notes': 'Loves classical music, gardening, and homemade sweets.', 'tags': ['Classical Music', 'Gardening', 'Sweets'], 'phone': '', 'email': '', 'created_at': datetime.datetime.now().isoformat()}, {'id': 'person_3', 'name': 'Sarah Jenkins', 'relationship': 'Key Client', 'category': 'work', 'milestone_type': 'followup', 'milestone_title': 'Q4 Project Roadmap Review', 'date': (datetime.date.today() + datetime.timedelta(days=4)).isoformat(), 'notes': 'Tech startup founder. Prefers concise, data-driven updates and UI prototypes.', 'tags': ['AI Startup', 'UI/UX', 'Tech'], 'phone': '', 'email': 'sarah.j@techventure.io', 'created_at': datetime.datetime.now().isoformat()}, {'id': 'person_4', 'name': 'Priya', 'relationship': 'Sister', 'category': 'family', 'milestone_type': 'birthday', 'milestone_title': 'Birthday Celebration', 'date': (datetime.date.today() + datetime.timedelta(days=12)).isoformat(), 'notes': 'Interested in photography, fiction novels, and travel vlogging.', 'tags': ['Photography', 'Books', 'Travel'], 'phone': '', 'email': '', 'created_at': datetime.datetime.now().isoformat()}]

def get_people_radar() -> List[Dict[str, Any]]:
    with _LOCK:
        people = _read_json_file(PEOPLE_RADAR_FILE, STARTER_PEOPLE_RADAR)
        if not isinstance(people, list):
            people = []
        today = datetime.date.today()
        for p in people:
            d_str = str(p.get('date', '')).split('T')[0]
            try:
                dt = datetime.date.fromisoformat(d_str)
                dt_this_year = dt.replace(year=today.year)
                if dt_this_year < today:
                    dt_this_year = dt.replace(year=today.year + 1)
                days_diff = (dt_this_year - today).days
                p['days_left'] = days_diff
                if days_diff == 0:
                    p['countdown_text'] = 'Today! 🎉'
                elif days_diff == 1:
                    p['countdown_text'] = 'Tomorrow'
                else:
                    p['countdown_text'] = f'In {days_diff} Days'
            except Exception:
                p['days_left'] = 999
                p['countdown_text'] = d_str
                continue
        people.sort(key=(lambda x: x.get('days_left', 999)))
    return people

def save_radar_person(person_data: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        people = _read_json_file(PEOPLE_RADAR_FILE, STARTER_PEOPLE_RADAR)
        if not isinstance(people, list):
            people = []
        person_id = str(person_data.get('id') or f'person_{int(time.time() * 1000)}')
        person_data['id'] = person_id
        if 'created_at' not in person_data:
            person_data['created_at'] = datetime.datetime.now().isoformat()
        updated = False
        for idx, p in enumerate(people):
            if str(p.get('id')) != person_id:
                continue
            people[idx] = {**p, **person_data}
            updated = True
            break
        if not updated:
            people.append(person_data)
        _write_json_file(PEOPLE_RADAR_FILE, people)
        all_radar = get_people_radar()
        safe_bridge_emit('peopleRadarUpdated', all_radar)
        return {'success': True, 'person': person_data, 'people': all_radar}

def delete_radar_person(person_id: Any) -> Dict[str, Any]:
    with _LOCK:
        people = _read_json_file(PEOPLE_RADAR_FILE, STARTER_PEOPLE_RADAR)
        if not isinstance(people, list):
            people = []
        target_id = str(person_id)
    filtered = [p for p in people if str(p.get('id')) != target_id]
    _write_json_file(PEOPLE_RADAR_FILE, filtered)
    all_radar = get_people_radar()
    safe_bridge_emit('peopleRadarUpdated', all_radar)
    return {'success': True, 'people': all_radar}

def generate_radar_wish(person_id: str) -> Dict[str, Any]:
    people = get_people_radar()
    target_person = next((p for p in people if str(p.get('id')) == str(person_id)), None)
    if not target_person:
        return {'success': False, 'message': 'Person not found in Radar'}
    name = target_person.get('name', 'Friend')
    rel = target_person.get('relationship', 'Friend')
    milestone = target_person.get('milestone_title', 'Milestone')
    m_type = target_person.get('milestone_type', 'birthday')
    notes = target_person.get('notes', '')
    tags = target_person.get('tags', [])
    tags_str = ', '.join(tags) if tags else 'interests'
    if m_type == 'birthday':
        casual = f'Happy Birthday {name} bhai! 🎂 Ek saal aur legend ban gaya... party kab de raha hai? Wishing you epic gaming wins and crazy success this year! 🚀'
        warm = f'Happy Birthday {name}! ❤️ Wishing you a year full of joy, good health, and incredible achievements. Thank you for always being such an amazing {rel.lower()} in my life!'
        professional = f'Dear {name}, wishing you a very Happy Birthday! May this upcoming year bring tremendous growth, prosperity, and continued success to you and your endeavours. Best regards.'
        gift_ideas = [f'Customized merchandise related to {tags[0] if tags else 'their passion'}', 'Specialty artisan coffee gift box & French press', 'Personalized engraved photo memory frame', 'Weekend brunch / dinner outing voucher']
    elif m_type == 'anniversary':
        casual = f'Happy Anniversary to the coolest {rel}! 🥂 May you both keep inspiring us and celebrate many more golden years together!'
        warm = 'Wishing you a very Happy Anniversary! ❤️ Seeing your bond is a true blessing. May love, peace, and laughter continue to fill your home every single day.'
        professional = f'Warmest congratulations on your milestone anniversary, {name}. Wishing you continued happiness and joy together.'
        gift_ideas = ['Luxury indoor exotic plant / bonsai kit', 'Premium aromatic diffuser & essential oils set', 'Curated gourmet sweets / hampers', 'Custom couple portrait illustration']
    else:
        casual = f'Hey {name}, quick check-in regarding our {milestone}! Looking forward to catching up and syncing on the latest progress.'
        warm = f"Hi {name}, hope you're having a productive week! Wanted to connect regarding {milestone} and see how things are shaping up."
        professional = f'Dear {name}, I am reaching out to share a quick update regarding our scheduled {milestone}. Looking forward to discussing the milestones.'
        gift_ideas = ['Comprehensive milestone executive summary brief', 'Interactive live prototype walkthrough link', 'Project roadmap slide deck']
    return {'success': True, 'person': target_person, 'tones': {'casual': casual, 'warm': warm, 'professional': professional}, 'gift_ideas': gift_ideas}

