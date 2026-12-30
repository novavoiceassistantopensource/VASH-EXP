'''
core/tools/common/reminder.py — Persistent Reminder and Timer Core for MJ & Platform Assistants
'''

import os
import sys
import json
import datetime
import time
import re
import threading
import logging
from typing import (List, Dict, Any, Optional)
log = logging.getLogger('Core.Tools.Reminder')
TOOL_PREFIX = 'reminder:'
IS_SILENT = True
TRIGGER_HINT = 'timer lagao, remind me at 3 PM, active reminders dikhao, alarm lagado'
REMINDERS_FILE = 'reminders.json'
file_lock = threading.Lock()

def parse_time_expression(expr: str) -> datetime.datetime:
    '''Parses relative expressions (30s, 5m, 1h) or absolute time strings (3:30 PM, 15:30).'''

    expr = expr.strip().lower()
    now = datetime.datetime.now()
    m_rel = re.match('^([\\d\\.]+)\\s*(s|sec|seconds?|m|min|minutes?|h|hr|hours?)$', expr)
    if m_rel:
        val = float(m_rel.group(1))
        unit = m_rel.group(2)
        if unit.startswith('s'):
            return now + datetime.timedelta(seconds=val)
        if unit.startswith('m'):
            return now + datetime.timedelta(minutes=val)
        if unit.startswith('h'):
            return now + datetime.timedelta(hours=val)
    if re.match('^\\d+$', expr):
        val = int(expr)
        return now + datetime.timedelta(minutes=val)
    formats = ['%H:%M', '%I:%M %p', '%I:%M%p', '%I %p', '%I%p', '%H:%M:%S']
    for fmt in formats:
        try:
            t = datetime.datetime.strptime(expr, fmt).time()
            target = datetime.datetime.combine(now.date(), t)
            if target < now:
                target += datetime.timedelta(days=1)
        except ValueError:
            continue
        return target
    raise ValueError(f"Could not parse time expression: '{expr}'")

def get_all_reminders() -> List[Dict[str, Any]]:
    '''Returns all stored reminders.'''

    with file_lock:
        if not os.path.exists(REMINDERS_FILE):
            return []
        try:
            with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            return []
    return data if isinstance(data, list) else []

def add_reminder(label: str, time_expr: str, action: str='') -> Dict[str, Any]:
    '''Adds a new reminder to persistent storage and notifies UI.'''

    target_time = parse_time_expression(time_expr)
    r_id = f'rem_{int(time.time() * 1000)}'
    new_item = {'id': r_id, 'created_time': datetime.datetime.now().isoformat(), 'target_time': target_time.isoformat(), 'time_expr': time_expr, 'label': label or 'Reminder', 'action': action or '', 'status': 'pending'}
    with file_lock:
        reminders = []
        if os.path.exists(REMINDERS_FILE):
            try:
                with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                    reminders = json.load(f)
                    if not isinstance(reminders, list):
                        reminders = []
            except Exception:
                reminders = []
    reminders.append(new_item)
    with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(reminders, f, indent=2)
    try:
        from core.bridge.emitters import safe_bridge_emit
        safe_bridge_emit('remindersUpdated', reminders)
    except Exception:
        pass
    return new_item

def delete_reminder(rem_id: str) -> List[Dict[str, Any]]:
    '''Deletes a reminder by ID and notifies UI.'''

    with file_lock:
        reminders = []
        if os.path.exists(REMINDERS_FILE):
            try:
                with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                    reminders = json.load(f)
                    if not isinstance(reminders, list):
                        reminders = []
            except Exception:
                reminders = []
    reminders = [r for r in reminders if str(r.get('id')) != str(rem_id)]
    with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(reminders, f, indent=2)
    try:
        from core.bridge.emitters import safe_bridge_emit
        safe_bridge_emit('remindersUpdated', reminders)
    except Exception:
        pass
    return reminders

def toggle_reminder_status(rem_id: str) -> List[Dict[str, Any]]:
    '''Toggles status of a reminder between completed and pending.'''

    with file_lock:
        reminders = []
        if os.path.exists(REMINDERS_FILE):
            try:
                with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                    reminders = json.load(f)
                    if not isinstance(reminders, list):
                        reminders = []
            except Exception:
                reminders = []
    for r in reminders:
        if str(r.get('id')) != str(rem_id):
            continue
        r['status'] = 'pending' if r.get('status') == 'completed' else 'completed'
        break
    with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(reminders, f, indent=2)
    try:
        from core.bridge.emitters import safe_bridge_emit
        safe_bridge_emit('remindersUpdated', reminders)
    except Exception:
        pass
    return reminders

def check_reminders_loop():
    '''Background polling loop (ticks every 1s) to trigger due reminders.'''

    log.info('⏰ Reminders background worker thread started.')
    while True:
        try:
            time.sleep(1.0)
            if not os.path.exists(REMINDERS_FILE):
                continue
        except Exception as e:
            log.error(f'Error in reminders background checker loop: {e}')
        try:
            with file_lock:
                pass
        except Exception as e:
            log.error(f'Error in reminders background checker loop: {e}')
        try:
            with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                reminders = json.load(f)
                if not isinstance(reminders, list):
                    pass
                else:
                    changed = False
                    now = datetime.datetime.now()
                    for r in reminders:
                        if r.get('status') != 'pending':
                            pass
        except Exception:
            try:
                pass
            except Exception as e:
                log.error(f'Error in reminders background checker loop: {e}')
        continue
        try:
            target_time = datetime.datetime.fromisoformat(r['target_time'])
        except Exception:
            pass
        if not now >= target_time:
            pass
        continue
        try:
            r['status'] = 'triggered'
            changed = True
            label = r.get('label', 'Reminder')
            log.info(f"⏰ [REMINDER TRIGGERED] '{label}' time is up!")
            try:
                from core.bridge.emitters import safe_bridge_emit
                safe_bridge_emit('chatUpdate', {'type': 'message', 'role': 'assistant', 'content': f'⏰ **TASK / REMINDER ALERT Boss!**\n\n"{label}" time is up!', 'ts': now.strftime('%H:%M')})
                safe_bridge_emit('taskTriggered', {'id': r.get('id'), 'label': label, 'time': now.strftime('%H:%M')})
                safe_bridge_emit('remindersUpdated', reminders)
            except Exception as em_err:
                log.warning(f'Bridge emit reminder error: {em_err}')
            else:
                action_tool = r.get('action') or r.get('tool')
                if action_tool:
                    pass
        except Exception as e:
            log.error(f'Error in reminders background checker loop: {e}')
        try:
            from core.context.session_context import get_session
            session = get_session()
            if session and hasattr(session, 'ui_text_queue'):
                alert_prompt = f'[SYSTEM TASK/REMINDER ALERT]: Scheduled reminder \'{label}\' time has arrived. Announce aloud immediately in friendly Hinglish: \'Boss, aapka reminder "{label}" ka time ho gaya hai!\''
                session.ui_text_queue.put(alert_prompt)
                log.info(f'🎙️ [REMINDER SPOKEN ALERT QUEUED]: {label}')
        except Exception as q_err:
            log.warning(f'Failed to queue spoken reminder alert: {q_err}')
        continue
        if changed:
            with file_lock:
                with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
                    json.dump(reminders, f, indent=2)
            try:
                pass
            except Exception as e:
                log.error(f'Error in reminders background checker loop: {e}')
        continue
    try:
        pass
    except Exception as e:
        log.error(f'Error in reminders background checker loop: {e}')

def run(args: str) -> str:
    '''Tool entry point for reminder: command.'''

    args = args.strip()
    if not args:
        return 'Reminder command format specify kijiye Boss.'
    parts = args.split('|')
    subcmd = parts[0].strip().lower()
    if subcmd == 'set':
        if len(parts) < 2:
            return 'Please specify time expression.'
        time_expr = parts[1].strip()
        label = parts[2].strip() if len(parts) > 2 else 'Timer/Reminder'
        try:
            item = add_reminder(label, time_expr)
            target_time = datetime.datetime.fromisoformat(item['target_time'])
            target_str = target_time.strftime('%I:%M:%S %p')
        except Exception as e:
            return f'Timer set karne me problem aayi Boss: {e}'
        return f'Timer set kar diya hai Boss! "{label}" ke liye targeted time hai {target_str}.'
    if subcmd == 'list':
        reminders = get_all_reminders()
        pending = [r for r in reminders if r.get('status') == 'pending']
        if not pending:
            return 'Abhi koi active reminders nahi hain Boss.'
        lines = ['Active Reminders and Timers:']
        for r in pending:
            target = datetime.datetime.fromisoformat(r['target_time'])
            target_str = target.strftime('%I:%M %p')
            lines.append(f'- ID: {r['id']} | "{r['label']}" | Target: {target_str} (time: {r['time_expr']})')
        return '\n'.join(lines)
    if subcmd == 'cancel':
        if len(parts) < 2:
            return 'Kise cancel karna hai Boss?'
        target_ref = parts[1].strip().lower()
        reminders = get_all_reminders()
        found = False
        label = ''
        for r in reminders:
            if r.get('status') != 'pending':
                continue
            if str(r.get('id')) != target_ref:
                if target_ref not in str(r.get('label', '')).lower():
                    continue
            r['status'] = 'cancelled'
            found = True
            label = r.get('label', '')
            break
        if found:
            with file_lock:
                with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
                    json.dump(reminders, f, indent=2)
            try:
                from core.bridge.emitters import safe_bridge_emit
                safe_bridge_emit('remindersUpdated', reminders)
            except Exception:
                pass
            return f'"{label}" wala reminder cancel kar diya hai Boss.'
        return f"Boss, '{target_ref}' naam ka koi pending reminder nahi mila."
    return f"Unknown reminder subcommand: '{subcmd}'. Try 'set', 'list', or 'cancel'."

_started = False
_lock = threading.Lock()

def start_reminder_thread():
    global _started
    with _lock:
        if not _started:
            t = threading.Thread(target=check_reminders_loop, daemon=True, name='MJ-RemindersChecker')
            t.start()
            _started = True

start_reminder_thread()
# WARNING: Decompyle incomplete
