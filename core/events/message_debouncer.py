'''
core/events/message_debouncer.py — High-Performance Message Burst Debouncer & Batcher.

When the same contact sends multiple consecutive messages in rapid succession
(e.g., "Where are you?", "Bro?", "Are you coming?"), this debouncer buffers the burst,
waits for the incoming stream to settle (~3.0s), and combines all new messages
into a single cohesive conversation turn for Gemini to generate ONE natural reply.
'''

import time
import uuid
import logging
import threading
from typing import (Dict, List, Any, Optional, Callable)
from dataclasses import dataclass, field
log = logging.getLogger('Eleven.Events.Debouncer')

@dataclass
class BurstMessage:
    content: str
    timestamp: float
    raw_id: Optional[Any] = None
    event_id: str = ''
    is_test: bool = False

@dataclass
class BatchedMessageBurst:
    '''Represents an aggregated burst of incoming messages from a specific sender.'''

    burst_id: str
    sender: str
    display_name: str
    messages: List[str] = field(default_factory=list)
    raw_messages: List[BurstMessage] = field(default_factory=list)
    first_received_time: float = field(default_factory=time.time)
    last_received_time: float = field(default_factory=time.time)
    timer: Optional[threading.Timer] = None
    first_event: Optional[Any] = None
    last_event: Optional[Any] = None
    custom_data: Dict[str, Any] = field(default_factory=dict)
    @property
    def sender_key(self) -> str:
        return self.sender.lower().strip()

    @property
    def combined_text(self) -> str:
        '''Merges all buffered message lines into a single coherent conversational turn.'''

        valid_lines = [m.strip() for m in self.messages if not m if m.strip()]
        return '\n'.join(valid_lines)


ContactBurst = BatchedMessageBurst

class MessageDebouncer:
    '''
    Thread-safe message burst debouncer for WhatsApp contacts.
    Batches rapid incoming messages per contact so Gemini responds once with full context.
    '''

    ''
    ''
    ''
    ''
    ''
    def __init__(self, settle_window_seconds: float=3.0, max_burst_window_seconds: float=8.0, on_burst_settled: Optional[Callable[[BatchedMessageBurst], None]]=None, debounce_window: Optional[float]=None, max_burst_window: Optional[float]=None):
        self.settle_window = debounce_window if debounce_window is not None else settle_window_seconds
        self.max_burst_window = max_burst_window if max_burst_window is not None else max_burst_window_seconds
        self.on_burst_settled = on_burst_settled
        self._lock = threading.RLock()
        self._pending_bursts = {}

    def add_message(self, sender: str, text: str, raw_event: Optional[Any]=None, metadata: Optional[Dict[str, Any]]=None, display_name: Optional[str]=None, content: Optional[str]=None, sender_key: Optional[str]=None, event_id: str='', raw_id: Optional[Any]=None, chat_rule: Optional[Dict[str, Any]]=None, initial_event: Optional[Any]=None, immediate_flush: bool=False) -> Optional[BatchedMessageBurst]:
        """
        Ingests an incoming message into the contact's pending burst buffer.
        Resets/starts the debounce timer unless max_burst_window is reached.
        """

        actual_sender = sender or sender_key or display_name or ''
        clean_key = actual_sender.lower().strip()
        if not clean_key:
            return
        clean_text = (text or content or '').strip()
        if not clean_text:
            return
        now = time.time()
        meta = dict(metadata or {})
        if chat_rule:
            meta['chat_rule'] = chat_rule
        ev = raw_event or initial_event
        with self._lock:
            burst = self._pending_bursts.get(clean_key)
            if burst is None:
                burst = BatchedMessageBurst(burst_id=f'burst_{int(now)}_{uuid.uuid4().hex[:6]}', sender=actual_sender, display_name=display_name or actual_sender, first_received_time=now, last_received_time=now, first_event=ev, last_event=ev, custom_data=meta)
                self._pending_bursts[clean_key] = burst
            msg_obj = BurstMessage(content=clean_text, timestamp=now, raw_id=raw_id, event_id=event_id, is_test=bool(getattr(ev, 'is_test', False)))
            burst.raw_messages.append(msg_obj)
            burst.messages.append(clean_text)
            burst.last_received_time = now
            burst.last_event = ev
            if meta:
                burst.custom_data.update(meta)
            if burst.timer:
                try:
                    burst.timer.cancel()
                except Exception:
                    pass
                burst.timer = None
            is_test_flag = bool(getattr(ev, 'is_test', False) or meta and meta.get('is_test', False))
            burst_duration = now - burst.first_received_time
            if immediate_flush or is_test_flag or burst_duration >= self.max_burst_window:
                log.info(f"[Debouncer] Immediate flush (test={is_test_flag}) for '{burst.display_name}' ({len(burst.messages)} messages)")
                self._flush_burst(clean_key)
                return burst
            timer = threading.Timer(self.settle_window, self._on_timer_fired, args=[clean_key])
            timer.daemon = True
            burst.timer = timer
            timer.start()
            log.info(f"[Debouncer] Buffered message #{len(burst.messages)} for '{burst.display_name}'. Settle window={self.settle_window}s.")
        return burst

    def _on_timer_fired(self, sender_key: str):
        '''Called when debounce window expires with no new incoming messages.'''

        self._flush_burst(sender_key)

    def _flush_burst(self, sender_key: str):
        '''Extracts burst from buffer and invokes the on_burst_settled callback.'''

        with self._lock:
            burst = self._pending_bursts.pop(sender_key, None)
            if not burst or not burst.messages:
                return
            if burst.timer:
                try:
                    try:
                        burst.timer.cancel()
                    except Exception:
                        pass
                finally:
                    pass
                burst.timer = None
        log.info(f"✅ [Debouncer] Burst settled for '{burst.display_name}': {len(burst.messages)} messages combined -> '{burst.combined_text}'")
        if self.on_burst_settled:
            try:
                self.on_burst_settled(burst)
            except Exception as e:
                log.error(f"[Debouncer] Error in on_burst_settled callback for '{burst.display_name}': {e}", exc_info=True)

    def flush_all(self):
        '''Flushes all currently pending bursts immediately.'''

        with self._lock:
            keys = list(self._pending_bursts.keys())
        for k in keys:
            self._flush_burst(k)

    def cancel_burst(self, sender_key: str):
        '''Cancels and discards a pending burst for a contact.'''

        clean_key = (sender_key or '').lower().strip()
        with self._lock:
            burst = self._pending_bursts.pop(clean_key, None)
            if burst and burst.timer:
                try:
                    burst.timer.cancel()
                    return
                except Exception:
                    pass

    def clear(self):
        '''Cancels all active timers and clears pending bursts.'''

        with self._lock:
            for burst in self._pending_bursts.values():
                if burst.timer:
                    try:
                        burst.timer.cancel()
                    except Exception:
                        continue
            self._pending_bursts.clear()


_global_debouncer: Optional[MessageDebouncer] = None
_debouncer_lock = threading.Lock()

def get_message_debouncer(on_burst_settled: Optional[Callable[[BatchedMessageBurst], None]]=None, settle_window_seconds: float=3.0, max_burst_window_seconds: float=8.0) -> MessageDebouncer:
    global _global_debouncer
    with _debouncer_lock:
        if _global_debouncer is None:
            _global_debouncer = MessageDebouncer(settle_window_seconds=settle_window_seconds, max_burst_window_seconds=max_burst_window_seconds, on_burst_settled=on_burst_settled)
        elif on_burst_settled is not None:
            _global_debouncer.on_burst_settled = on_burst_settled
        return _global_debouncer

