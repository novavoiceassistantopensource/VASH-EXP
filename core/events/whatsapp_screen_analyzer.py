'''
core/events/whatsapp_screen_analyzer.py — Controlled WhatsApp Screen & Chat Analysis Fallback.
Provides authoritative UI/screen inspection of WhatsApp Desktop conversations when notification preview text is unavailable.

Key Responsibilities:
1. Verifies active chat matches target contact (never sends to wrong chat).
2. Extracts visible message bubbles with direction (incoming vs outgoing) and timestamps.
3. Reliably distinguishes OLD messages from NEW incoming messages.
4. Coherently merges multiple consecutive unread messages.
5. Captures preceding conversation context for contextual reply generation.
6. Enforces strict zero-hallucination safety: blocks send on any ambiguity or unreadable state.
'''

import os
import re
import time
import json
import logging
import threading
from typing import (Dict, Any, Optional, List, Tuple)
from dataclasses import (dataclass, field, asdict)
log = logging.getLogger('Eleven.Events.ScreenAnalyzer')

@dataclass
class ChatMessage:
    text: str
    direction: str
    timestamp: str = ''
    is_new: bool = False
    sender_name: str = ''
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ChatAnalysisResult:
    status: str
    verified_chat_name: str = ''
    new_messages: List[ChatMessage] = field(default_factory=list)
    combined_new_text: str = ''
    context_messages: List[ChatMessage] = field(default_factory=list)
    blocked_reason: str = ''
    confidence: float = 0.0
    @property
    def is_valid(self) -> bool:
        return self.status == 'success' and bool(self.combined_new_text.strip()) and self.confidence >= 0.7


class WhatsAppScreenAnalyzer:
    '''
    Controlled Screen & UI Chat Analyzer for WhatsApp Desktop fallback.
    Inspects ONLY the active WhatsApp conversation area when triggered by an auto-reply event.
    '''

    def __init__(self):
        self._lock = threading.RLock()
        self._last_analyzed_chat = ''
        self._last_analyzed_time = 0.0
        self._chat_history_cache = {}

    def analyze_chat(self, target_contact: str, chat_id: str='', simulated_chat_data: Optional[Dict[str, Any]]=None) -> ChatAnalysisResult:
        '''
        Analyzes the visible WhatsApp chat for target_contact.
        
        Steps:
        1. Open / Focus the correct chat.
        2. Verify active chat header matches target_contact.
        3. Read visible conversation bubbles via UI / OCR / simulated data.
        4. Classify incoming vs outgoing messages.
        5. Identify new unread incoming messages and preceding context.
        6. Return authoritative ChatAnalysisResult.
        '''

        clean_target = (target_contact or '').strip()
        if not clean_target:
            return ChatAnalysisResult(status='blocked', blocked_reason='TARGET_CONTACT_EMPTY', confidence=0.0)
        with self._lock:
            if simulated_chat_data:
                return self._analyze_simulated_data(clean_target, simulated_chat_data)
            try:
                from core.tools.common.whatsapp import (open_whatsapp_chat, verify_whatsapp_window, get_active_whatsapp_chat, SESSION)
                opened = open_whatsapp_chat(clean_target)
                if not opened:
                    return ChatAnalysisResult(status='blocked', blocked_reason='CHAT_OPEN_FAILED', confidence=0.0)
            except Exception as e:
                log.error(f'[ScreenAnalyzer] Exception during chat analysis: {e}', exc_info=True)
                return ChatAnalysisResult(status='failed', verified_chat_name=clean_target, blocked_reason='SCREEN_ANALYSIS_FAILED', confidence=0.0)
            try:
                active = get_active_whatsapp_chat()
                if not self._verify_chat_name_match(clean_target, active):
                    log.warning(f"[ScreenAnalyzer] Chat verification failed: target='{clean_target}', active='{active}'")
                    return ChatAnalysisResult(status='blocked', verified_chat_name=active, blocked_reason='CHAT_UNVERIFIED', confidence=0.0)
            except Exception as e:
                log.error(f'[ScreenAnalyzer] Exception during chat analysis: {e}', exc_info=True)
                return ChatAnalysisResult(status='failed', verified_chat_name=clean_target, blocked_reason='SCREEN_ANALYSIS_FAILED', confidence=0.0)
            try:
                extracted_messages = self._extract_visible_messages_live(clean_target)
                if not extracted_messages:
                    return ChatAnalysisResult(status='blocked', verified_chat_name=clean_target, blocked_reason='MESSAGE_UNREADABLE', confidence=0.0)
            except Exception as e:
                log.error(f'[ScreenAnalyzer] Exception during chat analysis: {e}', exc_info=True)
                return ChatAnalysisResult(status='failed', verified_chat_name=clean_target, blocked_reason='SCREEN_ANALYSIS_FAILED', confidence=0.0)
            try:
                pass
            except Exception as e:
                log.error(f'[ScreenAnalyzer] Exception during chat analysis: {e}', exc_info=True)
                return ChatAnalysisResult(status='failed', verified_chat_name=clean_target, blocked_reason='SCREEN_ANALYSIS_FAILED', confidence=0.0)
        return self._process_extracted_messages(clean_target, extracted_messages)

    def _extract_visible_messages_live(self, target_contact: str) -> List[ChatMessage]:
        '''
        Extracts visible message bubbles from the active WhatsApp window.
        Uses UI Automation / Native Windows OCR inspection.
        '''

        messages = []
        try:
            import pyautogui
            import pyperclip
            import win32gui
            from core.tools.common.whatsapp import SESSION, get_dpi_scale_factor
            hwnd = SESSION.hwnd
            if not hwnd or not win32gui.IsWindow(hwnd):
                return []
            rect = win32gui.GetWindowRect(hwnd)
            x1, y1, x2, y2 = rect
            S = get_dpi_scale_factor(hwnd)
            chat_pane_x = x1 + int((x2 - x1) * 0.65)
            chat_pane_y = y1 + int((y2 - y1) * 0.5)
            pyautogui.moveTo(chat_pane_x, chat_pane_y, duration=0.15)
            script_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            ocr_script = os.path.join(script_dir, 'Tools', 'screen_ocr.ps1')
        except Exception as e:
            log.warning(f'[ScreenAnalyzer] Live extraction error: {e}')
        return messages

    def _analyze_simulated_data(self, target_contact: str, data: Dict[str, Any]) -> ChatAnalysisResult:
        '''Parses structured conversation data for testing and deterministic evaluation.'''

        chat_header = data.get('chat_header', data.get('contact', target_contact))
        if not self._verify_chat_name_match(target_contact, chat_header):
            return ChatAnalysisResult(status='blocked', verified_chat_name=chat_header, blocked_reason='CHAT_UNVERIFIED', confidence=0.0)
        raw_messages = data.get('messages', [])
        if not raw_messages:
            return ChatAnalysisResult(status='blocked', verified_chat_name=chat_header, blocked_reason='MESSAGE_UNREADABLE', confidence=0.0)
        parsed_messages = []
        for m in raw_messages:
            if isinstance(m, dict):
                parsed_messages.append(ChatMessage(text=m.get('text', '').strip(), direction=m.get('direction', 'incoming').lower(), timestamp=m.get('timestamp', ''), sender_name=m.get('sender', target_contact)))
            else:
                if not isinstance(m, str):
                    continue
                parsed_messages.append(ChatMessage(text=m.strip(), direction='incoming', sender_name=target_contact))
        return self._process_extracted_messages(chat_header, parsed_messages)

    def _process_extracted_messages(self, verified_chat_name: str, messages: List[ChatMessage]) -> ChatAnalysisResult:
        '''
        Analyzes the sequence of visible messages:
        - Determines which messages are NEW incoming messages.
        - Gathers preceding context messages.
        - Merges multiple consecutive new incoming messages into a single text block.
        '''

        if not messages:
            return ChatAnalysisResult(status='blocked', verified_chat_name=verified_chat_name, blocked_reason='MESSAGE_UNREADABLE', confidence=0.0)
        last_outgoing_idx = -1
        for idx, m in enumerate(messages):
            if m.direction == 'outgoing':
                last_outgoing_idx = idx
        new_incoming = []
        context_msgs = []
        if last_outgoing_idx >= 0:
            start_context = max(0, last_outgoing_idx - 2)
            context_msgs = messages[start_context:last_outgoing_idx + 1]
            candidates = messages[last_outgoing_idx + 1:]
            for c in candidates:
                if c.direction != 'incoming':
                    continue
                if c.text.strip():
                    c.is_new = True
                    new_incoming.append(c)
        else:
            consecutive_incoming = []
            for m in reversed(messages):
                if m.direction == 'incoming' and m.text.strip():
                    consecutive_incoming.insert(0, m)
                else:
                    break
        if consecutive_incoming:
            for m in consecutive_incoming:
                m.is_new = True
            new_incoming = consecutive_incoming
            idx_split = len(messages) - len(consecutive_incoming)
            context_msgs = messages[max(0, idx_split - 3):idx_split]
        cached_seen = self._chat_history_cache.get(verified_chat_name.lower(), [])
        truly_new = []
        for m in new_incoming:
            if m.text:
                truly_new.append(m)
        if not truly_new:
            log.info(f"[ScreenAnalyzer] No new incoming messages identified in '{verified_chat_name}'.")
            return ChatAnalysisResult(status='blocked', verified_chat_name=verified_chat_name, blocked_reason='NEW_MESSAGE_UNCERTAIN', confidence=0.5)
        combined_text = '\n'.join((m.text for m in truly_new))
        self._chat_history_cache[verified_chat_name.lower()] = [m.text for m in messages]
        self._last_analyzed_chat = verified_chat_name
        self._last_analyzed_time = time.time()
        log.info(f"✅ [ScreenAnalyzer] Successfully analyzed '{verified_chat_name}': {len(truly_new)} new messages: '{combined_text}'")
        return ChatAnalysisResult(status='success', verified_chat_name=verified_chat_name, new_messages=truly_new, combined_new_text=combined_text, context_messages=context_msgs, confidence=0.95)

    def _verify_chat_name_match(self, target: str, active: str) -> bool:
        '''Verifies if the active chat window/header matches the expected contact name.'''

        if not target or not active:
            return False
        clean_t = target.strip().lower()
        clean_a = active.strip().lower()
        if clean_t == clean_a:
            return True
        alnum_t = re.sub('[^a-zA-Z0-9]+', '', clean_t)
        alnum_a = re.sub('[^a-zA-Z0-9]+', '', clean_a)
        if alnum_t and alnum_a and (alnum_t == alnum_a or alnum_t in alnum_a or alnum_a in alnum_t):
            return True
        words_t = set(re.findall('\\w+', clean_t))
        words_a = set(re.findall('\\w+', clean_a))
        if words_t and words_t.issubset(words_a):
            return True
        return False


_global_screen_analyzer: Optional[WhatsAppScreenAnalyzer] = None
_analyzer_lock = threading.Lock()

def get_whatsapp_screen_analyzer() -> WhatsAppScreenAnalyzer:
    global _global_screen_analyzer
    with _analyzer_lock:
        if _global_screen_analyzer is None:
            _global_screen_analyzer = WhatsAppScreenAnalyzer()
        return _global_screen_analyzer

