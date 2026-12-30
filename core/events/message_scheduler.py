'''
core/events/message_scheduler.py — Persistent WhatsApp Scheduled Message Engine.

Allows scheduling one-time and recurring WhatsApp messages.
Schedules survive application restarts via whatsapp_schedules.json.
Runs a background daemon thread that executes messages at the target timestamp,
verifies delivery, updates status, and reschedules recurring cycles.
'''

import os
import re
import time
import json
import uuid
import logging
import threading
from datetime import datetime, timedelta
from typing import (Dict, List, Any, Optional, Tuple)
from dataclasses import (dataclass, field, asdict)
from core.config import USER_DATA_DIR, ELEVEN_DIR
log = logging.getLogger('Eleven.Events.Scheduler')

def _get_schedules_file():
    target_dir = USER_DATA_DIR if USER_DATA_DIR.exists() else ELEVEN_DIR
    return target_dir / 'whatsapp_schedules.json'

@dataclass
class ScheduledTask:
    task_id: str
    contact_name: str
    message_text: str
    scheduled_timestamp: float
    scheduled_time_str: str
    chat_id: str = ''
    is_recurring: bool = False
    recurring_frequency: str = 'none'
    status: str = 'pending'
    created_at: str = field(default_factory=(lambda: datetime.now().isoformat()))
    last_executed: Optional[str] = None
    retry_count: int = 0
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ScheduledTask':
        return cls(task_id=data.get('task_id', str(uuid.uuid4())[:8]), contact_name=data.get('contact_name', ''), message_text=data.get('message_text', ''), scheduled_timestamp=float(data.get('scheduled_timestamp', 0.0)), scheduled_time_str=data.get('scheduled_time_str', ''), chat_id=data.get('chat_id', ''), is_recurring=bool(data.get('is_recurring', False)), recurring_frequency=data.get('recurring_frequency', 'none'), status=data.get('status', 'pending'), created_at=data.get('created_at', datetime.now().isoformat()), last_executed=data.get('last_executed'), retry_count=int(data.get('retry_count', 0)))


def parse_schedule_time(time_expression: str) -> Tuple[float, str]:
    """
    Parses natural language and formatted time expressions into (epoch_timestamp, formatted_str).
    Supports:
    - 'in 10 minutes', 'in 1 hour', 'in 30 seconds', 'in 2 hours'
    - '8 PM', '8:30 PM', '8pm', '20:00', '20:30'
    - 'tomorrow at 9 AM', 'tomorrow 8 PM'
    - 'YYYY-MM-DD HH:MM:SS', 'YYYY-MM-DDTHH:MM:SS'
    """

    expr = time_expression.strip().lower()
    now = datetime.now()
    rel_match = re.match('^in\\s+(\\d+)\\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)?$', expr)
    if rel_match:
        val = int(rel_match.group(1))
        unit = (rel_match.group(2) or 'm').lower()
        if unit.startswith('s'):
            target_dt = now + timedelta(seconds=val)
        elif unit.startswith('h'):
            target_dt = now + timedelta(hours=val)
        elif unit.startswith('d'):
            target_dt = now + timedelta(days=val)
        else:
            target_dt = now + timedelta(minutes=val)
        return target_dt.timestamp(), target_dt.strftime('%Y-%m-%d %I:%M:%S %p')
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d %I:%M %p', '%Y-%m-%d %I:%M:%S %p', '%Y-%m-%dT%H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y %I:%M %p'):
        try:
            target_dt = datetime.strptime(time_expression.strip(), fmt)
        except ValueError:
            continue
        return target_dt.timestamp(), target_dt.strftime('%Y-%m-%d %I:%M:%S %p')
    is_tomorrow = 'tomorrow' in expr
    clean_time_str = expr.replace('tomorrow', '').replace('at', '').strip()
    time_matches = ['^(\\d{1,2}):(\\d{2})\\s*(am|pm)?$', '^(\\d{1,2})\\s*(am|pm)$', '^(\\d{1,2})$']
    for pattern in time_matches:
        m = re.match(pattern, clean_time_str)
        if not m:
            continue
        hour = int(m.group(1))
        minute = int(m.group(2)) if len(m.groups()) >= 2 and m.group(2) and m.group(2).isdigit() else 0
        ampm = m.group(len(m.groups())).lower() if m.group(len(m.groups())) in ('am', 'pm') else ''
        if ampm == 'pm' and hour < 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        target_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if is_tomorrow:
            target_dt += timedelta(days=1)
        elif target_dt <= now:
            target_dt += timedelta(days=1)
        return target_dt.timestamp(), target_dt.strftime('%Y-%m-%d %I:%M:%S %p')
    target_dt = now + timedelta(hours=1)
    return target_dt.timestamp(), target_dt.strftime('%Y-%m-%d %I:%M:%S %p')

class MessageScheduler:
    '''
    Thread-safe scheduled WhatsApp message manager and dispatcher.
    Persists all tasks to whatsapp_schedules.json and runs active execution worker.
    '''

    def __init__(self, file_path=None, identity_resolver=None):
        self.file_path = file_path or _get_schedules_file()
        self._lock = threading.RLock()
        self._resolver = identity_resolver
        self._tasks = {}
        self._worker_thread = None
        self._running = False
        self._last_mtime = 0.0
        self._start_time = time.time()
        self.load()

    def load(self):
        with self._lock:
            if os.path.exists(str(self.file_path)):
                try:
                    with open(str(self.file_path), 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            self._tasks = {t['task_id']: ScheduledTask.from_dict(t) for t in data if 'task_id' in t}
                        elif isinstance(data, dict):
                            self._tasks = {tid: ScheduledTask.from_dict(t) for tid, t in data.items()}
                except Exception as e:
                    log.warning(f'Failed to load whatsapp_schedules.json: {e}')
                self._last_mtime = os.path.getmtime(str(self.file_path))
                log.info(f'Loaded {len(self._tasks)} scheduled WhatsApp tasks from {self.file_path}')
                try:
                    pass
                except Exception as e:
                    log.warning(f'Failed to load whatsapp_schedules.json: {e}')
            else:
                self.save()

    def save(self):
        with self._lock:
            pass
        try:
            os.makedirs(os.path.dirname(str(self.file_path)), exist_ok=True)
            with open(str(self.file_path), 'w', encoding='utf-8') as f:
                data = {tid: t.to_dict() for tid, t in self._tasks.items()}
                json.dump(data, f, indent=2, ensure_ascii=False)
            if os.path.exists(str(self.file_path)):
                self._last_mtime = os.path.getmtime(str(self.file_path))
        except Exception as e:
            log.error(f'Failed to save whatsapp_schedules.json: {e}')

    def start(self):
        '''Starts the background worker thread.'''

        with self._lock:
            if self._running:
                return
            self._start_time = time.time()
            self._running = True
            self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name='WhatsAppMessageScheduler')
            self._worker_thread.start()
            log.info('⏰ WhatsApp MessageScheduler background worker started.')

    def stop(self):
        '''Stops the background worker thread.'''

        with self._lock:
            self._running = False
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)
        log.info('🛑 WhatsApp MessageScheduler stopped.')

    def schedule_message(self, contact_name: str, time_expression_or_timestamp: Any, message_text: str, is_recurring: bool=False, frequency: str='none') -> Tuple[bool, str, ScheduledTask]:
        '''Creates and registers a persistent scheduled message task.'''

        clean_contact = (contact_name or '').strip()
        clean_msg = (message_text or '').strip()
        if not clean_contact:
            return (False, 'Contact name is missing.', None)
        if not clean_msg:
            return (False, 'Message text is empty.', None)
        target_display = clean_contact
        target_chat_id = ''
        try:
            from core.events.identity_resolver import get_identity_resolver
            resolver = self._resolver or get_identity_resolver()
            res = resolver.resolve_chat(clean_contact, allow_create=True)
            if res.status == 'ambiguous':
                return False, res.message, None
            if res.identity:
                target_display = res.identity.resolved_chat_name
                target_chat_id = res.identity.chat_id
        except Exception as e:
            log.debug(f'Scheduler contact resolution warning: {e}')
        if isinstance(time_expression_or_timestamp, (int, float)):
            scheduled_ts = float(time_expression_or_timestamp)
            scheduled_str = datetime.fromtimestamp(scheduled_ts).strftime('%Y-%m-%d %I:%M:%S %p')
        else:
            scheduled_ts, scheduled_str = parse_schedule_time(str(time_expression_or_timestamp))
        task_id = f'sch_{int(time.time())}_{uuid.uuid4().hex[:6]}'
        task = ScheduledTask(task_id=task_id, contact_name=target_display, message_text=clean_msg, scheduled_timestamp=scheduled_ts, scheduled_time_str=scheduled_str, chat_id=target_chat_id, is_recurring=is_recurring, recurring_frequency=frequency if is_recurring else 'none', status='pending')
        with self._lock:
            self._tasks[task_id] = task
            self.save()
        log.info(f"✅ [Scheduler] Scheduled message for '{target_display}' at {scheduled_str} (ID={task_id}, chat_id={target_chat_id}): '{clean_msg}'")
        detail = f"Maine {target_display} ke liye message schedule kar diya hai. {scheduled_str} par send hoga: '{clean_msg}'."
        return True, detail, task

    def list_scheduled(self, status: Optional[str]='pending') -> List[ScheduledTask]:
        '''Returns list of scheduled tasks filtered by status.'''

        with self._lock:
            if status:
                return [t for t in self._tasks.values() if t.status == status]
            return list(self._tasks.values())

    def cancel_scheduled(self, task_id: str) -> Tuple[bool, str]:
        '''Cancels a pending scheduled task.'''

        clean_id = (task_id or '').strip()
        with self._lock:
            if clean_id in self._tasks:
                task = self._tasks[clean_id]
                task.status = 'cancelled'
                self.save()
                log.info(f"[Scheduler] Cancelled task {clean_id} for '{task.contact_name}'")
                return True, f'Maine {task.contact_name} ka scheduled message (ID: {clean_id}) cancel kar diya hai Boss.'
            for tid, t in self._tasks.items():
                if t.status != 'pending':
                    continue
                if clean_id.lower() not in t.contact_name.lower():
                    continue
                t.status = 'cancelled'
                self.save()
                log.info(f"[Scheduler] Cancelled task {tid} for '{t.contact_name}'")
                True, f'Maine {t.contact_name} ka scheduled message cancel kar diya hai Boss.'
                return
        return False, f"Boss, ID '{clean_id}' ke sath koi scheduled message nahi mila."

    def modify_scheduled(self, task_id: str, new_time_expr: Optional[str]=None, new_message: Optional[str]=None) -> Tuple[bool, str]:
        '''Modifies time or message text of an existing pending scheduled task.'''

        clean_id = (task_id or '').strip()
        with self._lock:
            target_task = self._tasks.get(clean_id)
            if not target_task:
                for t in self._tasks.values():
                    if t.status != 'pending':
                        continue
                    if clean_id.lower() not in t.contact_name.lower():
                        continue
                    target_task = t
                    break
            if not target_task or target_task.status != 'pending':
                return False, f"Boss, ID '{clean_id}' ka koi pending scheduled task nahi mila."
            if new_time_expr:
                ts, dt_str = parse_schedule_time(new_time_expr)
                target_task.scheduled_timestamp = ts
                target_task.scheduled_time_str = dt_str
            if new_message:
                target_task.message_text = new_message.strip()
            self.save()
            return True, f"Scheduled message updated for {target_task.contact_name}: {target_task.scheduled_time_str} -> '{target_task.message_text}'."

    def get_summary_text(self) -> str:
        '''Returns human-readable summary of pending scheduled messages.'''

        pending = self.list_scheduled(status='pending')
        if not pending:
            return 'Boss, abhi koi scheduled WhatsApp message pending nahi hai.'
        lines = ['📅 **Pending Scheduled WhatsApp Messages:**']
        for t in pending:
            recur_str = f' ({t.recurring_frequency})' if t.is_recurring else ''
            lines.append(f'• **{t.contact_name}** at `{t.scheduled_time_str}`{recur_str}: "{t.message_text}" [ID: `{t.task_id}`]')
        return '\n'.join(lines)

    def _worker_loop(self):
        '''Periodically inspects tasks and fires due messages.'''

        while self._running:
            try:
                now = time.time()
                due_tasks = []
                with self._lock:
                    for task in self._tasks.values():
                        if task.status != 'pending':
                            continue
                        if task.scheduled_timestamp < self._start_time - 60.0 and not task.is_recurring:
                            task.status = 'expired'
                            log.warning(f"⚠️ [Scheduler] Task {task.task_id} for '{task.contact_name}' expired (was scheduled for {task.scheduled_time_str}).")
                            continue
                        if now >= task.scheduled_timestamp:
                            due_tasks.append(task)
                for task in due_tasks:
                    self._execute_due_task(task)
            except Exception as e:
                log.error(f'[Scheduler] Worker loop error: {e}', exc_info=True)
            time.sleep(1.0)

    def _execute_due_task(self, task: ScheduledTask):
        '''Executes a single due scheduled message using WhatsApp automation.'''

        log.info(f"🚀 [Scheduler] Executing scheduled message for '{task.contact_name}' (ID={task.task_id}): '{task.message_text}'")
        try:
            from core.tools.common.whatsapp import send_whatsapp_reply
            success, detail = send_whatsapp_reply(task.contact_name, task.message_text)
            with self._lock:
                task.last_executed = datetime.now().isoformat()
                if success:
                    if task.is_recurring:
                        if task.recurring_frequency == 'weekly':
                            task.scheduled_timestamp += 604800.0
                        else:
                            task.scheduled_timestamp += 86400.0
                        task.scheduled_time_str = datetime.fromtimestamp(task.scheduled_timestamp).strftime('%Y-%m-%d %I:%M:%S %p')
                        task.status = 'pending'
                        log.info(f'✅ [Scheduler] Recurring task advanced to {task.scheduled_time_str}')
                    else:
                        task.status = 'completed'
                        log.info(f'✅ [Scheduler] Task {task.task_id} completed successfully.')
                else:
                    task.retry_count += 1
                    if task.retry_count >= 3:
                        task.status = 'failed'
                        log.error(f'❌ [Scheduler] Task {task.task_id} failed after 3 retries: {detail}')
                    else:
                        task.scheduled_timestamp = time.time() + 30.0
                        log.warning(f'⚠️ [Scheduler] Task {task.task_id} delivery failed. Retrying in 30s. Reason: {detail}')
                self.save()
        except Exception as e:
            log.error(f'[Scheduler] Execution exception for task {task.task_id}: {e}', exc_info=True)
            with self._lock:
                task.retry_count += 1
                if task.retry_count >= 3:
                    task.status = 'failed'
                else:
                    task.scheduled_timestamp = time.time() + 30.0
                self.save()
            if not None:
                pass


_global_scheduler: Optional[MessageScheduler] = None
_scheduler_lock = threading.Lock()

def get_message_scheduler() -> MessageScheduler:
    global _global_scheduler
    with _scheduler_lock:
        if _global_scheduler is None:
            _global_scheduler = MessageScheduler()
        return _global_scheduler

# WARNING: Decompyle incomplete
