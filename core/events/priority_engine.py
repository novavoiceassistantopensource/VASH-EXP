'''
core/events/priority_engine.py — Event Priority Calculation Engine.
Calculates event priority (LOW, MEDIUM, HIGH) to govern speech timing and queuing.
'''

import re
import logging
from enum import IntEnum
from typing import (Optional, Dict, Any)
log = logging.getLogger('Eleven.Events.Priority')

class EventPriority(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3

URGENT_KEYWORDS = ['\\b(urgent|emergency|asap|turant|jaldi|fast|critical|call me now|important|alert)\\b']

class PriorityEngine:
    '''Calculates priority of incoming normalized events.'''

    @staticmethod
    def evaluate(event: Any, rules_manager: Any=None) -> EventPriority:
        '''Helper to evaluate priority using a RulesManager instance.'''

        sender = getattr(event, 'sender', '') or ''
        chat_rule = None
        if rules_manager and hasattr(rules_manager, 'get_chat_rule'):
            chat_rule = rules_manager.get_chat_rule(sender)
        return PriorityEngine.calculate_priority(event, chat_rule)

    @staticmethod
    def calculate_priority(event: Any, chat_rule: Optional[Dict[str, Any]]=None) -> EventPriority:
        sender = getattr(event, 'sender', '') or ''
        content = getattr(event, 'content', '') or ''
        is_group = getattr(event, 'is_group', False)
        if chat_rule:
            rule_priority = chat_rule.get('priority', '').upper()
            if rule_priority == 'HIGH':
                return EventPriority.HIGH
            if rule_priority == 'LOW':
                return EventPriority.LOW
        if content:
            for pat in URGENT_KEYWORDS:
                if not re.search(pat, content, re.IGNORECASE):
                    continue
                return EventPriority.HIGH
        if is_group:
            return EventPriority.LOW
        if sender:
            return EventPriority.MEDIUM
        return EventPriority.LOW


