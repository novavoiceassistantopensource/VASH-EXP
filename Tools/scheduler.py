'''
Tools/scheduler.py — Universal Task Scheduler and Automation Core for MJ
'''

import os
import sys
import json
import datetime
import time
import re
import threading
import logging
log = logging.getLogger('MJ.scheduler')
TOOL_PREFIX = 'schedule:'
IS_SILENT = False
SCHEDULES_FILE = 'schedules.json'
file_lock = threading.Lock()

def parse_time_expression(expr: str) -> datetime.datetime:
    '''Parse relative or absolute time expressions into datetime.'''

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

def _get_agent_module():
    '''Dynamically get active agent module, guarding against Eleven stubs in MJ project.'''

    for mod_name in ('MJ.mj', 'mj', 'mj_engine', 'Eleven.eleven', 'eleven', 'Nova.nova', 'nova'):
        if mod_name in sys.modules:
            if sys.modules[mod_name] is not None:
                m = sys.modules[mod_name]
                if mod_name == 'mj' and hasattr(m, '__file__') and m.__file__:
                    if 'Eleven' in m.__file__:
                        continue
                return m
    try:
        import MJ.mj as m
        return m
    except Exception:
        pass
    try:
        import mj_engine as m
        return m
    except Exception:
        pass
    try:
        import mj as m
        if hasattr(m, '__file__') and m.__file__ and 'Eleven' in m.__file__:
            pass
        else:
            return m
    except Exception:
        pass
    try:
        import eleven as m
        return m
    except Exception:
        pass
    try:
        from Eleven import eleven as m
        return m
    except Exception:
        return

def check_schedules_loop():
    '''Background thread checking and executing scheduled tasks.'''

    mj = _get_agent_module()
    import Tools
    while True:
        try:
            time.sleep(2.0)
            if mj is None:
                mj = _get_agent_module()
            if not os.path.exists(SCHEDULES_FILE):
                continue
        except Exception as e:
            log.error(f'Error in schedules background loop: {e}', exc_info=True)
        try:
            with file_lock:
                pass
        except Exception as e:
            log.error(f'Error in schedules background loop: {e}', exc_info=True)
        try:
            with open(SCHEDULES_FILE, 'r', encoding='utf-8') as f:
                schedules = json.load(f)
        except Exception:
            try:
                pass
            except Exception as e:
                log.error(f'Error in schedules background loop: {e}', exc_info=True)
            continue
        changed = False
        now = datetime.datetime.now()
        for s in schedules:
            if s['status'] != 'pending':
                pass
        continue
        continue
        try:
            target_time = datetime.datetime.fromisoformat(s['target_time'])
            if not now >= target_time:
                pass
        except Exception as e:
            log.error(f'Error in schedules background loop: {e}', exc_info=True)
            try:
                s['status'] = 'triggered'
                changed = True
                cmd = s['command'].strip()
                log.info(f'📅 Triggering Scheduled Task: {cmd}')
                extracted_tool = None
                if cmd.startswith('[TOOL:') and cmd.endswith(']'):
                    extracted_tool = Tools.extract_tool(cmd)
                elif ':' in cmd and not cmd.startswith('http'):
                    extracted_tool = cmd
                if extracted_tool:
                    log.info(f'Executing scheduled tool directly: {extracted_tool}')
                    result = Tools.handle_tool(extracted_tool)
                    if mj and hasattr(mj, 'safe_bridge_emit'):
                        mj.safe_bridge_emit('chatUpdate', json.dumps({'type': 'message', 'role': 'assistant', 'content': f'📅 **SCHEDULED ACTION TRIGGERED Boss!**\n\nCommand: `{cmd}`\nResult: *{result}*', 'ts': now.strftime('%H:%M')}))
                    if not mj:
                        continue
                    if not hasattr(mj, 'ui_text_queue'):
                        continue
                    mj.ui_text_queue.put(f"[SYSTEM] Scheduled action executed: '{cmd}'. Result: '{result}'. Tell the Boss in your warm Hinglish MJ persona that the task has been completed successfully.")
                    continue
            except Exception as e:
                log.error(f'Error in schedules background loop: {e}', exc_info=True)
        if mj and hasattr(mj, 'safe_bridge_emit'):
            mj.safe_bridge_emit('chatUpdate', json.dumps({'type': 'message', 'role': 'assistant', 'content': f'📅 **SCHEDULED TASK TRIGGERED Boss!**\n\nTask: *"{cmd}"*', 'ts': now.strftime('%H:%M')}))
        if not mj:
            continue
        try:
            if not hasattr(mj, 'ui_text_queue'):
                continue
        except Exception as e:
            log.error(f'Error in schedules background loop: {e}', exc_info=True)
        if changed:
            with file_lock:
                with open(SCHEDULES_FILE, 'w', encoding='utf-8') as f:
                    json.dump(schedules, f, indent=2)
        continue
    try:
        mj.ui_text_queue.put(f"[SYSTEM] Scheduled task triggered: '{cmd}'. Please execute this action now by calling appropriate tools or responding to the Boss in Hinglish.")
        # WARNING: continue outside loop (unrecovered structure)
    except Exception as e:
        log.error(f'Error in schedules background loop: {e}', exc_info=True)
        try:
            pass
        except Exception as e:
            log.error(f'Error in schedules background loop: {e}', exc_info=True)

def run(args: str) -> str:
    args = args.strip()
    if not args:
        return "Schedule command format specify kijiye Boss. Try 'set', 'list', or 'cancel'."
    parts = args.split('|')
    subcmd = parts[0].strip().lower()
    if subcmd == 'set':
        if len(parts) < 3:
            return 'Please specify time expression and command to schedule. Format: set|TIME_EXPR|COMMAND'
        time_expr = parts[1].strip()
        command = parts[2].strip()
        try:
            target_time = parse_time_expression(time_expr)
            s_id = int(time.time() * 1000)
            new_schedule = {'id': s_id, 'created_time': datetime.datetime.now().isoformat(), 'target_time': target_time.isoformat(), 'time_expr': time_expr, 'command': command, 'status': 'pending'}
            with file_lock:
                schedules = []
                if os.path.exists(SCHEDULES_FILE):
                    try:
                        with open(SCHEDULES_FILE, 'r', encoding='utf-8') as f:
                            schedules = json.load(f)
                    except Exception:
                        pass
        except Exception as e:
            return f'Task schedule karne me error aayi Boss: {e}'
        schedules.append(new_schedule)
        with open(SCHEDULES_FILE, 'w', encoding='utf-8') as f:
            json.dump(schedules, f, indent=2)
        try:
            target_str = target_time.strftime('%d-%m-%Y %I:%M:%S %p')
        except Exception as e:
            return f'Task schedule karne me error aayi Boss: {e}'
        return f'Task schedule kar diya hai Boss! Command "{command}" ko {target_str} par execute karungi.'
    if subcmd == 'list':
        with file_lock:
            if not os.path.exists(SCHEDULES_FILE):
                return 'Abhi koi tasks scheduled nahi hain Boss.'
        try:
            try:
                with open(SCHEDULES_FILE, 'r', encoding='utf-8') as f:
                    schedules = json.load(f)
            except Exception:
                return 'Schedules read nahi ho paye Boss.'
        finally:
            if not None:
                pass
            return
        pending = [s for s in schedules if s['status'] == 'pending']
        if not pending:
            return 'Abhi koi pending scheduled tasks nahi hain Boss.'
        lines = ['Active Scheduled Tasks:']
        for s in pending:
            target = datetime.datetime.fromisoformat(s['target_time'])
            target_str = target.strftime('%I:%M:%S %p')
            lines.append(f'- ID: {s['id']} | Command: "{s['command']}" | Target: {target_str} ({s['time_expr']})')
        return '\n'.join(lines)
    if subcmd == 'cancel':
        if len(parts) < 2:
            return 'Kis task schedule ko cancel karna hai Boss?'
        target_ref = parts[1].strip().lower()
        with file_lock:
            if not os.path.exists(SCHEDULES_FILE):
                return 'Koi tasks scheduled nahi hain Boss.'
            try:
                with open(SCHEDULES_FILE, 'r', encoding='utf-8') as f:
                    schedules = json.load(f)
            except Exception:
                return 'Schedules read nahi ho paye Boss.'
            found = False
            cmd_desc = ''
            for s in schedules:
                if s['status'] != 'pending':
                    continue
                if str(s['id']) != target_ref:
                    if target_ref not in s['command'].lower():
                        continue
                s['status'] = 'cancelled'
                found = True
                cmd_desc = s['command']
                break
            if found:
                with open(SCHEDULES_FILE, 'w', encoding='utf-8') as f:
                    json.dump(schedules, f, indent=2)
                return f'Scheduled task "{cmd_desc}" cancel kar diya hai Boss.'
        return f"Boss, '{target_ref}' matching ka koi pending schedule nahi mila."
    return f"Unknown scheduler subcommand: '{subcmd}'. Try 'set', 'list', or 'cancel'."

_started = False
_lock = threading.Lock()

def start_scheduler_thread():
    global _started
    with _lock:
        if not _started:
            threading.Thread(target=check_schedules_loop, daemon=True, name='MJ-SchedulerChecker').start()
            _started = True

# WARNING: Decompyle incomplete
