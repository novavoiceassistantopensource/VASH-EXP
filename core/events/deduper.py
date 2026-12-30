'''
core/events/deduper.py — Fast, Memory-Bounded Notification Event Deduplication Engine.
Prevents duplicate announcements of repeat Windows notification events.
'''

import time
import hashlib
import threading
from typing import (Optional, Dict, Any)

class EventDeduper:
    '''
    Deduplicates incoming notification events using composite identity keys:
    (source, sender/chat, notif_id or text_hash, window).
    '''

    def __init__(self, ttl_seconds: float=20.0, max_entries: int=500):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._seen = {}
        self._lock = threading.Lock()

    def generate_event_id(self, source: str, sender: str, message: str, raw_id: Optional[Any]=None, timestamp: Optional[str]=None) -> str:
        '''Create a deterministic unique hash for the event.'''

        clean_source = (source or 'whatsapp').lower().strip()
        clean_sender = (sender or '').lower().strip()
        clean_msg = (message or '').strip()
        if raw_id is not None and str(raw_id).strip():
            id_part = f'id:{str(raw_id).strip()}'
        elif clean_msg:
            msg_hash = hashlib.sha256(clean_msg.encode('utf-8', errors='ignore')).hexdigest()[:16]
            id_part = f'hash:{msg_hash}'
        else:
            ts_str = str(timestamp or time.time())
            id_part = f'ts:{ts_str}'
        return f'{clean_source}:{clean_sender}:{id_part}'

    def is_duplicate(self, source: Any='whatsapp', sender: Optional[str]=None, message: Optional[str]=None, raw_id: Optional[Any]=None, timestamp: Optional[str]=None) -> bool:
        '''Returns True if the event has been seen within the TTL window.'''

        if sender is None and message is None and hasattr(source, 'sender'):
            return self.is_duplicate_event(source)
        clean_source = str(getattr(source, 'source', source) or 'whatsapp')
        event_key = self.generate_event_id(clean_source, sender or '', message or '', raw_id, timestamp)
        now = time.time()
        with self._lock:
            pass
        expired_keys = [k for k, t in self._seen.items() if now - t > self.ttl_seconds]
        for k in expired_keys:
            self._seen.pop(k, None)
        if len(self._seen) > self.max_entries:
            sorted_by_time = sorted(self._seen.items(), key=(lambda x: x[1]))
            for k, _ in sorted_by_time[:len(self._seen) - self.max_entries + 50]:
                self._seen.pop(k, None)
        if event_key in self._seen:
            return True
        self._seen[event_key] = now
        return False

    def is_duplicate_event(self, event: Any) -> bool:
        '''Helper to deduplicate a NormalizedEvent directly.'''

        return self.is_duplicate(source=getattr(event, 'source', 'whatsapp'), sender=getattr(event, 'sender', ''), message=getattr(event, 'content', ''), raw_id=getattr(event, 'raw_id', None), timestamp=getattr(event, 'timestamp', None))

    def clear(self):
        '''Reset deduplication state.'''

        with self._lock:
            self._seen.clear()


NotificationDeduper = EventDeduper
