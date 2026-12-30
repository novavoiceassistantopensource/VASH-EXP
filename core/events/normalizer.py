'''
core/events/normalizer.py — WhatsApp & System Notification Normalizer.
Standardizes raw notification events into structured, validated event objects.
NEVER fabricates sender names or message content.
'''

import time
import re
from dataclasses import dataclass, field
from typing import (Optional, Dict, Any)

@dataclass
class NormalizedEvent:
    event_id: str
    source: str
    sender: str
    content: str
    has_preview: bool = True
    is_group: bool = False
    group_name: str = ''
    timestamp: float = field(default_factory=time.time)
    raw_id: Optional[str] = None
    is_test: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)
    def to_dict(self) -> Dict[str, Any]:
        return {'event_id': self.event_id, 'source': self.source, 'sender': self.sender, 'content': self.content, 'has_preview': self.has_preview, 'is_group': self.is_group, 'group_name': self.group_name, 'timestamp': self.timestamp, 'raw_id': self.raw_id, 'is_test': self.is_test, 'metadata': self.metadata}

    def get_voice_announcement(self) -> str:
        '''
        Builds the exact deterministic announcement required by specification.
        Never hallucinates sender or preview content.
        '''

        if not self.sender:
            return 'Boss, you have a new WhatsApp message.'
        if not self.has_preview or not self.content.strip():
            return f"Boss, you have a new WhatsApp message from {self.sender}, but I couldn't read the message preview."
        clean_text = self.content.strip()
        if len(clean_text) > 120:
            clean_text = clean_text[:115] + '...'
        return f"Boss, you have a WhatsApp message from {self.sender}: '{clean_text}' Shall I reply?"

    def get_proactive_alert_phrase(self) -> str:
        return self.get_voice_announcement()

    @property
    def text(self) -> str:
        return self.content


class EventNormalizer:
    '''Normalizes raw notification events from Windows into NormalizedEvent.'''

    @staticmethod
    def normalize(raw: Dict[str, Any], is_simulated: bool=False, is_test: bool=False) -> NormalizedEvent:
        '''Unified normalizer accepting dicts from listener or test suites.'''

        test_flag = is_simulated or is_test or raw.get('is_test', False) or raw.get('is_simulated', False)
        if 'app' in raw or 'title' in raw:
            norm = EventNormalizer.normalize_windows_notification(raw, is_test=test_flag)
            if norm:
                return norm
        sender = str(raw.get('sender', raw.get('title', ''))).strip()
        msg = str(raw.get('text', raw.get('content', raw.get('body', '')))).strip()
        source = str(raw.get('source', 'whatsapp')).strip()
        raw_id = str(raw.get('id', raw.get('raw_id', ''))).strip() or None
        return EventNormalizer.normalize_direct_event(sender=sender, message=msg, source=source, raw_id=raw_id, is_test=test_flag)

    @staticmethod
    def normalize_windows_notification(raw: Dict[str, Any], is_test: bool=False) -> Optional[NormalizedEvent]:
        '''
        Parses raw dict from notif_listener.ps1:
        {
            "event": "notification",
            "id": 11993,
            "app": "WhatsApp",
            "title": "Rahul" or "Group Name",
            "body": "Are you coming tomorrow?",
            "time": "2026-09-14T15:56:27+05:30"
        }
        '''

        app = str(raw.get('app', '')).strip()
        app_id = str(raw.get('app_id', '')).strip()
        is_whatsapp = 'whatsapp' in app.lower() or 'whatsapp' in app_id.lower() or is_test
        if not is_whatsapp:
            return
        title_val = raw.get('title', raw.get('sender', ''))
        body_val = raw.get('body', raw.get('text', raw.get('content', '')))
        if isinstance(title_val, (list, tuple)):
            if len(title_val) > 0:
                raw_title = str(title_val[0]).strip()
                if len(title_val) > 1 and not body_val:
                    raw_body = ' '.join((str(x).strip() for x in title_val[1:])).strip()
                else:
                    raw_body = str(body_val).strip() if body_val else ''
            else:
                raw_title = ''
                raw_body = str(body_val).strip() if body_val else ''
        else:
            raw_title = str(title_val or '').strip()
            raw_body = str(body_val or '').strip()
            if raw_title.startswith('[') and raw_title.endswith(']'):
                try:
                    import ast
                    parsed_l = ast.literal_eval(raw_title)
                    if isinstance(parsed_l, (list, tuple)) and len(parsed_l) > 0:
                        raw_title = str(parsed_l[0]).strip()
                        if len(parsed_l) > 1 and not raw_body:
                            raw_body = ' '.join((str(x).strip() for x in parsed_l[1:])).strip()
                except Exception:
                    pass
        raw_id = str(raw.get('id', raw.get('raw_id', ''))).strip() if raw.get('id') is not None or raw.get('raw_id') is not None else None
        sender = ''
        group_name = ''
        is_group = False
        content = ''
        has_preview = True
        if raw_title:
            sender = raw_title
        if raw_body:
            content = raw_body
        if content.startswith('~') or ':' in content:
            group_match = re.match('^~?([^:]+):\\s*(.*)$', content, re.DOTALL)
            if group_match:
                sub_sender = group_match.group(1).strip()
                sub_body = group_match.group(2).strip()
                if sender and sender != sub_sender:
                    group_name = sender
                    is_group = True
                    sender = sub_sender
                    content = sub_body
        placeholder_phrases = ['you may have new messages', 'new messages', 'checking for new messages', 'whatsapp web is currently active', 'tap to open']
        if content.lower().strip() in placeholder_phrases or not content.strip():
            has_preview = False
            content = ''
        event_id = f'wa_{raw_id or int(time.time() * 1000)}'
        return NormalizedEvent(event_id=event_id, source='whatsapp', sender=sender, content=content, has_preview=has_preview, is_group=is_group, group_name=group_name, timestamp=time.time(), raw_id=raw_id, is_test=is_test, metadata=raw, raw=raw)

    @staticmethod
    def normalize_direct_event(sender: str, message: str='', source: str='whatsapp', raw_id: Optional[str]=None, is_test: bool=False) -> NormalizedEvent:
        '''Construct NormalizedEvent from direct API / simulator arguments.'''

        clean_sender = (sender or '').strip()
        clean_msg = (message or '').strip()
        has_preview = bool(clean_msg)
        event_id = f'{source}_{raw_id or int(time.time() * 1000)}'
        return NormalizedEvent(event_id=event_id, source=source, sender=clean_sender, content=clean_msg, has_preview=has_preview, is_group=False, group_name='', timestamp=time.time(), raw_id=raw_id, is_test=is_test, metadata={'direct': True})


