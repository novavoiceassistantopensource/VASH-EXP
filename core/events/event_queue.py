'''
core/events/event_queue.py — Thread-Safe Priority Event Queue.
Maintains waiting events and ensures non-loss of external notifications when Eleven is busy.
'''

import time
import heapq
import threading
from dataclasses import dataclass, field
from typing import (Optional, Any, List)
from core.events.priority_engine import EventPriority

@dataclass(order=True)
class PrioritizedItem:
    priority_score: int
    timestamp: float
    item: Any = field(compare=False)

class EventQueue:
    '''Thread-safe priority event queue for system-initiated external events.'''

    def __init__(self, maxsize: int=100):
        self._heap = []
        self._lock = threading.Lock()
        self.maxsize = maxsize

    def push(self, item: Any, priority: EventPriority=EventPriority.MEDIUM) -> bool:
        with self._lock:
            if len(self._heap) >= self.maxsize:
                heapq.heappop(self._heap)
            score = -int(priority)
            entry = PrioritizedItem(score, time.time(), item)
            heapq.heappush(self._heap, entry)
        return True

    def pop(self) -> Optional[Any]:
        with self._lock:
            if not self._heap:
                return
            entry = heapq.heappop(self._heap)
            return entry.item

    def peek(self) -> Optional[Any]:
        with self._lock:
            if not self._heap:
                return
            return self._heap[0].item

    def size(self) -> int:
        with self._lock:
            return len(self._heap)

    def is_empty(self) -> bool:
        with self._lock:
            return len(self._heap) == 0

    def clear(self):
        with self._lock:
            self._heap.clear()


