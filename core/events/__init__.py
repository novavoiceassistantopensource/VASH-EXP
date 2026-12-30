'''
core/events — Eleven Proactive Companion & Event Subsystem.
'''

from core.events.deduper import EventDeduper
from core.events.normalizer import EventNormalizer, NormalizedEvent
from core.events.rules_manager import RulesManager
from core.events.policy_classifier import PolicyClassifier, PolicyDecision
from core.events.priority_engine import PriorityEngine, EventPriority
from core.events.event_queue import EventQueue
from core.events.whatsapp_listener import WhatsAppEventListener
from core.events.event_engine import EventEngine, get_event_engine
__all__ = ['EventDeduper', 'EventNormalizer', 'NormalizedEvent', 'RulesManager', 'PolicyClassifier', 'PolicyDecision', 'PriorityEngine', 'EventPriority', 'EventQueue', 'WhatsAppEventListener', 'EventEngine', 'get_event_engine']
