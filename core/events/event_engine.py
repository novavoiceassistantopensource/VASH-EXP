'''
core/events/event_engine.py — Central Event Engine for Eleven.
Coordinates WhatsApp notification detection, deduplication, rules, safety classification,
priority queuing, proactive voice alerts, and safe auto-replies.
'''

import re
import time
import json
import logging
import threading
from typing import (Optional, Dict, Any, List)
from core.events.deduper import EventDeduper
from core.events.normalizer import EventNormalizer, NormalizedEvent
from core.events.rules_manager import RulesManager, get_rules_manager
from core.events.policy_classifier import PolicyClassifier, PolicyDecision
from core.events.priority_engine import PriorityEngine, EventPriority
from core.events.event_queue import EventQueue
from core.events.whatsapp_listener import WhatsAppEventListener
from core.events.llm_auto_reply import (get_llm_auto_reply_engine, LLMAutoReplyEngine, is_sensitive_or_requires_human)
from core.events.message_debouncer import (get_message_debouncer, MessageDebouncer, BatchedMessageBurst)
from core.events.message_scheduler import (get_message_scheduler, MessageScheduler, ScheduledTask)
from core.bridge.emitters import safe_bridge_emit, async_bridge_emit
from core.context.session_context import get_session, VoiceState
log = logging.getLogger('Eleven.Events.Engine')

class EventEngine:
    '''Central proactive companion, debounced multi-contact auto-reply, and scheduled message orchestrator.'''

    def __init__(self, rules_manager: Optional[RulesManager]=None):
        self.rules_manager = rules_manager or get_rules_manager()
        self.deduper = EventDeduper(ttl_seconds=20.0)
        self.normalizer = EventNormalizer()
        self.classifier = PolicyClassifier()
        self.priority_engine = PriorityEngine()
        self.event_queue = EventQueue(maxsize=100)
        self.llm_auto_reply = get_llm_auto_reply_engine()
        self.debouncer = get_message_debouncer(on_burst_settled=self._on_debounced_burst_settled, settle_window_seconds=3.0, max_burst_window_seconds=8.0)
        self.scheduler = get_message_scheduler()
        self.start_time = time.time()
        self.listener = WhatsAppEventListener(on_notification=self.on_raw_notification)
        self._lock = threading.RLock()
        self._recent_activities = []
        self._is_processing_event = False

    def start(self):
        '''Starts the notification listener daemon and scheduled message worker.'''

        self.start_time = time.time()
        self.listener.start()
        self.scheduler.start()
        log.info('🌟 Eleven EventEngine active and listening for external events & schedules.')

    def stop(self):
        '''Stops the notification listener and scheduler.'''

        self.listener.stop()
        self.scheduler.stop()
        self.debouncer.flush_all()
        log.info('🛑 Eleven EventEngine stopped.')

    def on_raw_notification(self, raw_data: Dict[str, Any], is_simulated: bool=False, is_test: bool=False):
        """
        Main entrypoint for all raw notifications captured from Windows or test simulator.
        Executes discrete, decoupled stages:
        Stage 1: Detect, normalize, filter, deduplicate & prioritize
        Stage 2: Announce incoming message according to user's Message Announcement setting
        Stage 3: Process auto-reply / custom response or prepare user decision state
        Stage 4: Generate reply (via Gemini in debounced burst worker)
        Stage 5: Send reply
        Stage 6: Verify send & record tracking
        Stage 7: Return to standby
        """

        t_detect_start = time.monotonic()
        is_test_flag = bool(is_simulated or is_test or raw_data.get('is_test', False))
        event = self.normalizer.normalize_windows_notification(raw_data, is_test=is_test_flag)
        if not event:
            return
        if not is_test_flag:
            if event.timestamp and event.timestamp < self.start_time - 3.0:
                log.info(f"[WA] Ignored pre-boot notification from '{event.sender}' (timestamp={event.timestamp}, boot={self.start_time})")
                return
        if not self.rules_manager.is_monitoring_enabled() and not is_test:
            log.info(f"[WA] MONITORING_OFF -> Event ignored for sender='{event.sender}'")
            return
        if self.deduper.is_duplicate(source=event.source, sender=event.sender, message=event.content, raw_id=event.raw_id, timestamp=str(event.timestamp)):
            log.info(f"[WA] EVENT_DEDUPLICATED id={event.event_id} sender='{event.sender}'")
            return
        log.info(f"[WA] EVENT_DETECTED sender='{event.sender}' preview_len={len(event.content)} is_test={is_test}")
        chat_rule = self.rules_manager.get_chat_rule(event.sender, chat_id=event.raw_id)
        is_auto_reply = False
        is_custom_response = False
        active_custom_rule = None
        if chat_rule and chat_rule.get('enabled', True):
            mode = chat_rule.get('mode')
            if mode == 'auto_reply':
                is_auto_reply = True
            elif mode == 'custom_response':
                is_custom_response = True
                active_custom_rule = chat_rule
            elif mode == 'notify':
                is_auto_reply = False
                is_custom_response = False
        elif self.rules_manager.is_global_custom_response_enabled():
            is_custom_response = True
            active_custom_rule = self.rules_manager.get_global_custom_response()
        elif self.rules_manager.is_global_auto_reply_enabled():
            is_auto_reply = True
        if (is_auto_reply or is_custom_response) and not self.rules_manager.is_within_schedule():
            log.info('[WA] Auto/Custom-reply active but outside configured working hours schedule. Falling back to notify.')
            is_auto_reply = False
            is_custom_response = False
        priority = self.priority_engine.calculate_priority(event, chat_rule)
        log.info(f'[WA] EVENT_PRIORITY={priority.name}')
        self._record_activity(event, status='processing')
        if event.has_preview and event.content:
            is_sensitive, sensitive_reason = is_sensitive_or_requires_human(event.content)
            if is_sensitive:
                log.warning(f"[WA] SENSITIVE_TOPIC_BLOCKED for '{event.sender}': {sensitive_reason}")
                alert_text = f"Boss, {event.sender} sent a sensitive message regarding {sensitive_reason}: '{event.content}'. Please decide how to reply."
                self._handle_proactive_alert_flow(event, EventPriority.HIGH, t_detect_start, custom_alert_text=alert_text)
                return
        try:
            if is_custom_response and active_custom_rule:
                log.info(f"[WA] RULE_MATCH=custom_response sender='{event.sender}' (Silent background execution)")
                self._handle_custom_response_flow(event, active_custom_rule, t_detect_start, chat_rule=chat_rule)
                return
            if is_auto_reply:
                log.info(f"[WA] RULE_MATCH=auto_reply sender='{event.sender}'")
                if self.rules_manager.should_voice_announce_auto_reply():
                    pass
            try:
                self._announce_incoming_message(event, priority, t_detect_start)
            except Exception as ae:
                log.error(f'[WA] Stage 2 (Announcement) error: {ae}', exc_info=True)
            else:
                self._handle_auto_reply_flow(event, t_detect_start, chat_rule=chat_rule)
                return
        except Exception as re_err:
            log.error(f'[WA] Event dispatch error: {re_err}', exc_info=True)

    def _handle_auto_reply_flow(self, event: NormalizedEvent, t_detect_start: float, chat_rule: Optional[Dict[str, Any]]=None):
        '''Processes auto-reply trigger by routing into MessageDebouncer for burst aggregation and safety checks.'''

        target_name = (chat_rule.get('resolved_chat_name') if chat_rule else None) or event.sender
        chat_id = chat_rule.get('chat_id') if chat_rule else ''
        log.info(f"[WA] AUTO_REPLY_QUEUED_FOR_DEBOUNCE sender='{target_name}' (raw='{event.sender}')")
        if not event.has_preview or not event.content.strip():
            log.info('[WA] MESSAGE_SOURCE=screen')
            log.info(f"[WA] MESSAGE_PAYLOAD_UNAVAILABLE -> Initiating Screen Analysis Fallback for '{target_name}'")
            try:
                from core.events.whatsapp_screen_analyzer import get_whatsapp_screen_analyzer
                analyzer = get_whatsapp_screen_analyzer()
                sim_data = None
                if getattr(event, 'raw', None) and isinstance(event.raw, dict):
                    sim_data = event.raw.get('simulated_screen_data')
                analysis_res = analyzer.analyze_chat(target_name, chat_id=chat_id, simulated_chat_data=sim_data)
                if analysis_res.is_valid:
                    event.content = analysis_res.combined_new_text
                    event.has_preview = True
                    log.info(f"[WA] SCREEN_FALLBACK_SUCCESS: Read '{analysis_res.combined_new_text}' ({len(analysis_res.new_messages)} messages) for '{target_name}'")
                    for m in analysis_res.new_messages:
                        txt = getattr(m, 'text', str(m)).strip()
                        if txt:
                            self.debouncer.add_message(sender=event.sender, text=txt, raw_event=event, metadata={'chat_rule': chat_rule, 'is_custom_response': False, 't_detect_start': t_detect_start, 'context_messages': analysis_res.context_messages})
                    return
                blocked_reason = analysis_res.blocked_reason or 'SCREEN_ANALYSIS_FAILED'
                log.info(f"[WA] NEW_MESSAGE_UNCERTAIN / AUTO_REPLY_BLOCKED: {blocked_reason} for '{target_name}'")
                self._record_activity(event, status='auto_reply_blocked', note=f'Screen analysis blocked: {blocked_reason}')
                alert_text = f"Boss, I detected {target_name}'s message, but couldn't read its content, so I didn't send a reply."
                self._handle_proactive_alert_flow(event, EventPriority.HIGH, t_detect_start, custom_alert_text=alert_text)
            except Exception as e:
                log.error(f'[WA] Screen fallback error: {e}', exc_info=True)
                alert_text = f"Boss, I detected {target_name}'s message, but couldn't read its content, so I didn't send a reply."
                self._handle_proactive_alert_flow(event, EventPriority.HIGH, t_detect_start, custom_alert_text=alert_text)
            return
        self.debouncer.add_message(sender=event.sender, text=event.content, raw_event=event, metadata={'chat_rule': chat_rule, 'is_custom_response': False, 't_detect_start': t_detect_start})

    def _on_debounced_burst_settled(self, burst: BatchedMessageBurst):
        '''
        Callback fired by MessageDebouncer when incoming messages from a sender have settled.
        Aggregates all burst messages, executes policy & sensitivity analysis, calls Gemini,
        and executes verified WhatsApp reply send with auto-minimization.
        '''

        sender = burst.sender
        messages = burst.messages
        combined_text = burst.combined_text
        meta = burst.custom_data or {}
        chat_rule = meta.get('chat_rule') or self.rules_manager.get_chat_rule(sender)
        is_custom_response = meta.get('is_custom_response', False)
        active_custom_rule = meta.get('custom_rule') or (self.rules_manager.get_global_custom_response() if self.rules_manager.is_global_custom_response_enabled() else None)
        t_detect_start = meta.get('t_detect_start', time.monotonic())
        event = burst.last_event or burst.first_event
        context_msgs = meta.get('context_messages', [])
        target_name = (chat_rule.get('resolved_chat_name') if chat_rule else None) or sender
        chat_id = chat_rule.get('chat_id') if chat_rule else ''
        log.info(f"[WA] BURST_SETTLED target='{target_name}' count={len(messages)} combined='{combined_text}'")
        if self.rules_manager.is_message_already_processed(chat_id or target_name, message_text=combined_text):
            log.info(f"[WA] BURST_DEDUPLICATED target='{target_name}' (already processed)")
            return
        is_sensitive, sensitive_reason = is_sensitive_or_requires_human(combined_text)
        if is_sensitive:
            log.warning(f"[WA] SENSITIVE_TOPIC_BLOCKED for '{target_name}': {sensitive_reason}")
            alert_text = f"Boss, {target_name} sent a message regarding {sensitive_reason}: '{combined_text}'. Please decide how to reply."
            if event:
                self._handle_proactive_alert_flow(event, EventPriority.HIGH, t_detect_start, custom_alert_text=alert_text)
            return
        decision, reason = self.classifier.classify(target_name, combined_text)
        log.info(f'[WA] MESSAGE_CLASSIFICATION={decision.value} (reason: {reason})')
        if decision == PolicyDecision.DO_NOT_REPLY:
            log.info(f"[WA] DO_NOT_REPLY: Suppressed response to '{target_name}' (spam/scam)")
            if event:
                self._record_activity(event, status='ignored', note='Spam/Scam policy suppressed')
            return
        for msg in messages:
            self.rules_manager.add_chat_history(chat_id or target_name, msg, sender=target_name, is_user=False)
        if is_custom_response and active_custom_rule:
            exact_msg = active_custom_rule.get('exact_message', '')
            instr = active_custom_rule.get('instruction', '')
            if exact_msg and exact_msg.strip():
                reply_text = exact_msg.strip()
            else:
                reply_text = self._generate_auto_reply(sender=target_name, incoming_message=messages, context_messages=context_msgs, chat_id=chat_id, custom_instruction=instr)
        else:
            custom_instr = None
            if chat_rule and chat_rule.get('instruction'):
                custom_instr = chat_rule.get('instruction')
            elif self.rules_manager.is_global_custom_response_enabled():
                gcr = self.rules_manager.get_global_custom_response()
                custom_instr = gcr.get('instruction')
            reply_text = self._generate_auto_reply(sender=target_name, incoming_message=messages, context_messages=context_msgs, chat_id=chat_id, custom_instruction=custom_instr)
        log.info(f"[WA] REPLY_GENERATED for '{target_name}': '{reply_text}'")
        if not reply_text:
            log.info(f"[WA] NO_REPLY generated for '{target_name}'. Skipping automatic send.")
            return
        def _send_worker():
            try:
                from core.tools.common.whatsapp import send_whatsapp_reply, minimize_whatsapp
                send_target = sender if sender else target_name
                res = send_whatsapp_reply(send_target, reply_text)
                success = res[0] if isinstance(res, (tuple, list)) and len(res) > 0 else bool(res)
                msg = res[1] if isinstance(res, (tuple, list)) and len(res) > 1 else str(res)
                if success:
                    log.info(f"[WA] SEND_VERIFIED: Reply sent successfully to '{target_name}'")
                try:
                    minimize_whatsapp()
                except Exception as me:
                    log.warning(f'[WA] Minimize error: {me}')
                else:
                    if event:
                        self._record_activity(event, status='auto_replied', reply=reply_text)
                    self.rules_manager.add_chat_history(chat_id or target_name, reply_text, sender='You', is_user=True)
                    self.rules_manager.record_processed_message(chat_id=chat_id or target_name, message_text=combined_text, message_id=str(burst.burst_id))
                    self.rules_manager.record_last_reply(target_name, combined_text, reply_text, 'sent')
                    self.rules_manager.record_last_reply(sender, combined_text, reply_text, 'sent')
                    safe_bridge_emit('whatsappActivity', json.dumps({'type': 'auto_reply_sent', 'sender': target_name, 'incoming': combined_text, 'reply': reply_text, 'status': 'sent', 'time': time.strftime('%H:%M')}))
                    if self.rules_manager.should_voice_announce_auto_reply():
                        self._inject_voice_text(f'Replied to {target_name}.')
                        return
                        log.error(f"[WA] REPLY_FAILED for '{target_name}': {msg}")
                        if event:
                            self._record_activity(event, status='send_failed', note=msg)
                        self.rules_manager.record_last_reply(target_name, combined_text, reply_text, f'failed: {msg}')
                        self._inject_voice_text(f"Boss, I couldn't send the auto-reply to {target_name}: {msg}")
                        safe_bridge_emit('whatsappActivity', json.dumps({'type': 'auto_reply_failed', 'sender': target_name, 'incoming': combined_text, 'error': msg, 'time': time.strftime('%H:%M')}))
            except Exception as e:
                log.error(f'[WA] Burst reply send error: {e}', exc_info=True)

        threading.Thread(target=_send_worker, daemon=True, name='WA-BurstReplySender').start()

    def _handle_custom_response_flow(self, event: NormalizedEvent, custom_rule: Dict[str, Any], t_detect_start: float, chat_rule: Optional[Dict[str, Any]]=None):
        '''Processes custom response trigger by routing into MessageDebouncer for burst aggregation.'''

        target_name = (chat_rule.get('resolved_chat_name') if chat_rule else None) or event.sender
        chat_id = chat_rule.get('chat_id') if chat_rule else ''
        log.info(f"[WA] CUSTOM_RESPONSE_QUEUED_FOR_DEBOUNCE sender='{target_name}' (raw='{event.sender}')")
        if not event.has_preview or not event.content.strip():
            log.info('[WA] MESSAGE_SOURCE=screen')
            try:
                from core.events.whatsapp_screen_analyzer import get_whatsapp_screen_analyzer
                analyzer = get_whatsapp_screen_analyzer()
                sim_data = None
                if getattr(event, 'raw', None) and isinstance(event.raw, dict):
                    sim_data = event.raw.get('simulated_screen_data')
                analysis_res = analyzer.analyze_chat(target_name, chat_id=chat_id, simulated_chat_data=sim_data)
                if analysis_res.is_valid:
                    event.content = analysis_res.combined_new_text
                    event.has_preview = True
                    for m in analysis_res.new_messages:
                        txt = getattr(m, 'text', str(m)).strip()
                        if txt:
                            self.debouncer.add_message(sender=event.sender, text=txt, raw_event=event, metadata={'chat_rule': chat_rule, 'is_custom_response': True, 'custom_rule': custom_rule, 't_detect_start': t_detect_start, 'context_messages': analysis_res.context_messages})
                    return
                blocked_reason = analysis_res.blocked_reason or 'SCREEN_ANALYSIS_FAILED'
                log.info(f"[WA] CUSTOM_RESPONSE_BLOCKED: {blocked_reason} for '{target_name}'")
                self._record_activity(event, status='custom_response_blocked', note=blocked_reason)
            except Exception as e:
                log.error(f'[WA] Screen fallback error in custom response: {e}')
            return
        self.debouncer.add_message(sender=event.sender, text=event.content, raw_event=event, metadata={'chat_rule': chat_rule, 'is_custom_response': True, 'custom_rule': custom_rule, 't_detect_start': t_detect_start})

    def _generate_auto_reply(self, sender: str, incoming_message: Any, context_messages: Optional[List[Any]]=None, chat_id: str='', custom_instruction: Optional[str]=None) -> str:
        '''
        Generates a natural, context-aware reply using Gemini reasoning.
        Inspects rolling conversation history, sender style, and custom instructions.
        Never sounds like an AI assistant, customer support, or notification bot.
        '''

        chat_key = chat_id or sender
        history = self.rules_manager.get_chat_history(chat_key, limit=10) if hasattr(self.rules_manager, 'get_chat_history') else []
        settings = self.rules_manager.get_whatsapp_settings()
        ai_enabled = settings.get('ai_processing_enabled', True)
        if not ai_enabled:
            log.info('[WA] AI processing disabled in Privacy Controls. Falling back to courteous standard response.')
            return 'Hey, I saw your message. Will get back to you shortly.'
        tone = str(settings.get('reply_tone', 'natural')).lower()
        global_custom = (settings.get('custom_instruction') or '').strip()
        tone_guidance = ''
        if tone == 'casual':
            tone_guidance = 'Tone guideline: Keep the reply very short, relaxed, and casual.'
        elif tone == 'professional':
            tone_guidance = 'Tone guideline: Keep the reply polite, polished, and professional.'
        elif tone == 'custom' and global_custom:
            tone_guidance = f'User Directive: {global_custom}'
        combined_instructions = []
        if global_custom and tone != 'custom':
            combined_instructions.append(f'Global Directive: {global_custom}')
        if tone_guidance:
            combined_instructions.append(tone_guidance)
        if custom_instruction and custom_instruction.strip():
            combined_instructions.append(f'Contact Specific Directive: {custom_instruction.strip()}')
        effective_instr = '\n'.join(combined_instructions) if combined_instructions else None
        reply = self.llm_auto_reply.generate_reply(sender=sender, incoming_message=incoming_message, context_messages=context_messages, chat_history=history, custom_instruction=effective_instr)
        return reply

    def _generate_custom_response(self, sender: str, incoming_message: str, instruction: str='', exact_message: str='', include_name: bool=True, chat_id: str='', context_messages: Optional[List[Any]]=None) -> str:
        '''
        Generates custom response text based on fixed verbatim text or natural instruction.
        Preserves exact message verbatim if provided.
        Otherwise uses dynamic Gemini reasoning to weave instruction into natural first-person reply.
        '''

        if exact_message and exact_message.strip():
            return exact_message.strip()
        clean_instr = (instruction or '').strip()
        chat_key = chat_id or sender
        history = self.rules_manager.get_chat_history(chat_key, limit=10) if hasattr(self.rules_manager, 'get_chat_history') else []
        return self.llm_auto_reply.generate_reply(sender=sender, incoming_message=incoming_message, context_messages=context_messages, chat_history=history, custom_instruction=clean_instr)

    def _announce_incoming_message(self, event: NormalizedEvent, priority: EventPriority, t_detect_start: float, custom_alert_text: Optional[str]=None):
        '''
        Stage 2: Delivers voice announcement for incoming message according to user settings.
        Independent stage: does not suppress or block auto-reply.
        '''

        settings = self.rules_manager.get_whatsapp_settings()
        if not settings.get('announcements_enabled', True):
            log.info(f"[WA] Announcements disabled in Settings. Skipping voice alert for '{event.sender}'.")
            return
        mode = str(settings.get('announcement_mode', 'name_and_message')).lower()
        if mode == 'off':
            log.info(f"[WA] Announcement mode is 'off'. Skipping voice alert for '{event.sender}'.")
            return
        session = get_session()
        user_speaking = getattr(session, 'system_state', '') == VoiceState.USER_SPEAKING or session.mic_instance and getattr(session.mic_instance, '_speech_active', False)
        assistant_speaking = session.speaker_instance and session.speaker_instance.is_active() or getattr(session, 'assistant_turn_active', False) and not getattr(session, 'is_in_standby', False) and getattr(session, 'gemini_ready', False) or getattr(session, 'tool_executing', False)
        if user_speaking or assistant_speaking:
            log.info(f'[WA] EVENT_QUEUED for announcement (Eleven/User busy: user_speaking={user_speaking}, asst_speaking={assistant_speaking})')
            self.event_queue.push(event, priority=priority)
            self._record_activity(event, status='queued')
            return
        if custom_alert_text:
            alert_text = custom_alert_text
        elif mode == 'name_only':
            alert_text = f'Boss, you have a new WhatsApp message from {event.sender or 'someone'}.'
        elif mode == 'full_message':
            clean_txt = (event.content or '').strip()
            if len(clean_txt) > 120:
                clean_txt = clean_txt[:115] + '...'
            alert_text = f"New WhatsApp message: '{clean_txt}'." if clean_txt else f'New WhatsApp message from {event.sender or 'someone'}.'
        else:
            alert_text = event.get_voice_announcement()
        latency_ms = (time.monotonic() - t_detect_start) * 1000.0
        log.info(f'⏱️ [WA] Detection-to-alert dispatch latency: {latency_ms:.1f}ms (mode={mode})')
        show_preview = settings.get('show_message_preview', True)
        preview_text = event.content if show_preview else '[Message preview hidden]'
        safe_bridge_emit('whatsappActivity', json.dumps({'type': 'alert_dispatched', 'sender': event.sender, 'preview': preview_text, 'alert': alert_text, 'time': time.strftime('%H:%M')}))
        prompt = f'[SYSTEM PROACTIVE WHATSAPP EVENT]: A WhatsApp message arrived from {event.sender or 'someone'}.\nMessage text: \'{event.content if event.has_preview and show_preview else '[No preview available]'}\'\nInstruction: Inform Boss respectfully right now in 1 sentence: "{alert_text}".'
        is_test_flag = getattr(event, 'is_test', False) or getattr(event, 'is_simulated', False)
        if getattr(session, 'is_in_standby', False) and not is_test_flag:
            log.info('[WA] PROACTIVE WAKE: Waking Eleven from Standby for WhatsApp event.')
            session.is_in_standby = False
            session.is_wake_word_reconnect = False
            session.is_proactive_event_wake = True
            session.proactive_alert_prompt = f'[SYSTEM PROACTIVE WHATSAPP EVENT]: User received an actual WhatsApp message from {event.sender or 'someone'}.\nMessage Content: \'{event.content if event.has_preview and show_preview else '[No preview available]'}\'\nSpoken Announcement to deliver: "{alert_text}"\nInstruction: Speak ONLY the exact single sentence announcement to Boss in natural Hinglish tone: "{alert_text}" and return to standby or await instructions.'
            if getattr(session, 'standby_wake_event', None) is not None:
                if session.session_loop and session.session_loop.is_running():
                    session.session_loop.call_soon_threadsafe(session.standby_wake_event.set)
                    return
                session.standby_wake_event.set()
                return
            return
        self._inject_voice_text(prompt)

    def _prepare_user_decision_state(self, event: NormalizedEvent):
        '''Sets active event context in session when no auto-reply is configured, allowing user to reply by voice.'''

        session = get_session()
        session.active_event_context = event.to_dict()
        session.event_interaction_active = True
        session.event_interaction_expiry = time.time() + 20.0
        self._record_activity(event, status='waiting_user_decision')

    def _handle_proactive_alert_flow(self, event: NormalizedEvent, priority: EventPriority, t_detect_start: float, custom_alert_text: Optional[str]=None):
        '''Backwards-compatible wrapper for proactive alert flow.'''

        self._announce_incoming_message(event, priority, t_detect_start, custom_alert_text=custom_alert_text)
        self._prepare_user_decision_state(event)

    def _dispatch_proactive_alert(self, event: NormalizedEvent, t_detect_start: float, custom_alert_text: Optional[str]=None):
        '''Backwards-compatible wrapper for alert dispatch.'''

        self._announce_incoming_message(event, EventPriority.MEDIUM, t_detect_start, custom_alert_text=custom_alert_text)

    def process_next_queued_event(self):
        '''Called when Eleven finishes a conversation turn to process waiting queued events.'''

        if self.event_queue.is_empty():
            return
        event = self.event_queue.pop()
        if not event:
            return
        log.info(f"[WA] DEQUEUING event for sender='{event.sender}' after turn completion.")
        session = get_session()
        by_the_way_announcement = f"By the way boss, {event.sender} sent you a WhatsApp message: '{event.content}' Shall I reply?" if event.has_preview and event.content else f'By the way boss, you have a WhatsApp message from {event.sender}.'
        session.active_event_context = event.to_dict()
        session.event_interaction_active = True
        session.event_interaction_expiry = time.time() + 20.0
        prompt = f'[QUEUED WHATSAPP EVENT]: Previous turn completed. Deliver this follow-up announcement smoothly: "{by_the_way_announcement}"'
        self._inject_voice_text(prompt)

    def _inject_voice_text(self, text: str):
        """Injects prompt into Eleven's text queue so Gemini Live delivers it."""

        session = get_session()
        session.ui_text_queue.put(text)

    def handle_voice_rule_command(self, query: str) -> Optional[str]:
        '''
        Parses natural language commands to update WhatsApp monitoring and auto-reply rules.
        Returns confirmation string if command matched, or None if unrelated.
        '''

        raw_q = (query or '').strip()
        q = raw_q.lower()
        if not q:
            return
        reply_query = re.search('(?:what did you reply to|what was the reply to|kya reply diya|kya message bheja|kya bola)\\s+([a-zA-Z0-9_ ]+)', q) or re.search('([a-zA-Z0-9_ ]+?)\\s+(?:ko kya reply diya|ko kya message bheja|ko kya bola)', q)
        if reply_query:
            contact = reply_query.group(1).strip().title()
            last = self.rules_manager.get_last_reply(contact)
            if last:
                return f"Maine {last['contact']} ko reply bheja: '{last['reply']}'."
            return f'Boss, {contact} ko koi recent auto-reply send nahi kiya gaya.'
        if any((p in q for p in ('scheduled messages', 'scheduled message dikhao', 'pending messages', 'kya koi message scheduled hai', 'show scheduled', 'list scheduled'))):
            return self.scheduler.get_summary_text()
        cancel_match = re.search('(?:cancel scheduled message (?:to|for)?|cancel schedule (?:to|for)?)\\s+([a-zA-Z0-9_ ]+)', q) or re.search('([a-zA-Z0-9_ ]+?)\\s+ka\\s+scheduled\\s+message\\s+cancel\\s+(?:kar do|karo)', q)
        if cancel_match:
            target = cancel_match.group(1).strip()
            ok, msg = self.scheduler.cancel_scheduled(target)
            return msg
        sch_match = re.search('(?:send|schedule|bhejna|bhej dena|message karna)\\s+([a-zA-Z0-9_ ]+?)\\s+(?:a message\\s+)?(?:at|in|ko)\\s+([0-9a-zA-Z:\\s]+?)\\s+(?:saying|that|ki|:)\\s+(.+)', raw_q, re.IGNORECASE) or re.search('([a-zA-Z0-9_ ]+?)\\s+ko\\s+([0-9a-zA-Z:\\s]+?(?:baje|am|pm|minutes?|hours?|tomorrow|kal))\\s+(?:message\\s+)?(?:bhej dena|bhejna|karna)\\s+(?:ki\\s+|saying\\s+|:\\s*)?(.+)', raw_q, re.IGNORECASE)
        if sch_match:
            c_name = sch_match.group(1).strip().title()
            t_expr = sch_match.group(2).strip()
            t_expr_clean = t_expr.replace('baje', '').replace('shaam', 'pm').replace('subah', 'am').replace('kal', 'tomorrow').strip()
            msg_body = sch_match.group(3).strip().strip('"\'')
            if c_name and t_expr_clean and msg_body:
                ok, res_text, _ = self.scheduler.schedule_message(c_name, t_expr_clean, msg_body)
                return res_text
        if any((p in q for p in ('ye auto response band kar do', 'ye auto response band karo', 'auto response band kar do', 'auto response band karo', 'custom reply off kar do', 'custom reply band kar do', 'custom response off kar do', 'custom response band kar do', 'custom response band karo', 'ab sabko ye mat bolna', 'ab sabko ye message mat bhejna', 'stop custom response'))):
            return self.rules_manager.disable_global_custom_response()
        if any((p in q for p in ('stop whatsapp auto-replies', 'stop whatsapp auto replies', 'stop auto replies', 'stop all auto-replies', 'auto reply off kar do', 'auto reply band kar do', 'auto reply band karo', 'sab auto reply band karo', 'auto replies off karo'))):
            return self.rules_manager.disable_all_auto_replies()
        exact_match = re.search('(?:sabko exactly ye message bhejna|sabko exact ye message bhejna|exactly ye message bhejna|exact ye message bhejna)[:\\s]+[\\"\']?([^\\"\']+)[\\"\']?', raw_q, re.IGNORECASE)
        if exact_match:
            exact_text = exact_match.group(1).strip()
            return self.rules_manager.set_global_custom_response(exact_message=exact_text, instruction=exact_text)
        mod_match = re.search('(?:message change karke|custom message change karke)\\s+(?:bolna|bol dena|keh dena|bhejna)\\s+(.+)', raw_q, re.IGNORECASE)
        if mod_match:
            new_instr = mod_match.group(1).strip().rstrip('.')
            return self.rules_manager.set_global_custom_response(instruction=new_instr)
        group_match = re.search('sirf\\s+([a-zA-Z0-9_]+)\\s+ko\\s+(?:ye\\s+)?(?:message|reply)\\s+bhejna', raw_q, re.IGNORECASE)
        if group_match:
            group_name = group_match.group(1).strip().lower()
            cr = self.rules_manager.get_global_custom_response()
            instr = cr.get('instruction', '') or cr.get('exact_message', '')
            return self.rules_manager.set_global_custom_response(instruction=instr, target_group=group_name)
        cr_patterns = ['(?:whenever anyone|whoever|anyone who|if anyone|whenever anybody)\\s+messages?\\s*(?:me)?\\s*,?\\s*(?:tell them|tell everyone|tell all|bol dena|bata dena|say|kehna)\\s+(.+)', '(?:tell everyone|tell everybody|tell all|tell them)\\s+(.+)', '(?:ab\\s+)?(?:jo bhi|koi bhi)\\s+(?:whatsapp\\s+(?:pe\\s+|par\\s+)?)?message\\s+(?:aaye|kare|bheje)\\s*,?\\s*(?:sabko|usko|unhe)?\\s*(?:bol dena|bata dena|keh dena|bolna|bata do|bol do|kehna)\\s+(.+)', '(?:sabko|sbko)\\s+(?:bol dena|bata dena|keh dena|bolna|bata do|bol do|kehna)\\s+(.+)', '(.+?)\\s*,\\s*sabko\\s+(?:ye\\s+)?(?:bata dena|bol dena|keh dena|bolna|kehna)']
        for pat in cr_patterns:
            m = re.search(pat, raw_q, re.IGNORECASE)
            if m:
                instruction_text = m.group(1).strip().rstrip('.')
                return self.rules_manager.set_global_custom_response(instruction=instruction_text)
        if any((p in q for p in ('keep an eye on whatsapp', 'watch my whatsapp', 'monitor whatsapp', 'whatsapp monitor karo', 'whatsapp par dhyan rakhna', 'keep watching whatsapp'))):
            return self.rules_manager.set_monitoring_enabled(True)
        if any((p in q for p in ('stop monitoring whatsapp', 'turn off whatsapp monitoring', 'whatsapp monitor mat karo', 'whatsapp monitoring band karo'))):
            return self.rules_manager.set_monitoring_enabled(False)
        if any((p in q for p in ('reply to normal whatsapp messages yourself', 'normal messages ka reply khud kar dena', 'normal whatsapp messages khud handle karo', 'reply to normal messages automatically', 'keep auto-reply on', 'keep auto reply on', 'keep autoreply on', 'auto-reply on rakho', 'auto reply on rakho', 'whatever message comes, reply yourself', 'whatever message comes reply yourself', 'jo bhi message aaye tum khud reply karo', 'jo bhi message aaye khud reply karo', 'sabke liye auto reply on', 'sabko auto reply karo', 'turn on global auto-reply', 'turn on global auto reply', 'enable global auto-reply'))):
            return self.rules_manager.set_global_auto_reply(True)
        if any((p in q for p in ('what whatsapp rules are active', 'whatsapp rules dikhao', 'active whatsapp rules', 'show whatsapp rules', 'kaun kaun se auto replies on hain', 'active auto replies', 'auto reply status'))):
            return self.rules_manager.get_all_rules_summary()
        stop_patterns = ['(?:stop automatically replying to|stop replying to|stop auto reply to|stop auto reply for)\\s+([a-zA-Z0-9_ ]+)', '([a-zA-Z0-9_ ]+?)\\s+(?:ka auto reply band kar do|ka auto reply band karo|ka auto reply off kar do|ka auto reply off karo|ke liye auto reply band kar do|ke liye auto reply band karo|ke liye auto reply off kar do|ke liye auto reply off karo|ko auto reply mat karo|ko reply mat karo|ka auto-reply band kar do|ka auto-reply off kar do|ke messages ka auto-reply off kar do)']
        for pat in stop_patterns:
            m = re.search(pat, q)
            if m:
                contact = m.group(1).strip().title()
                if contact:
                    return self.rules_manager.disable_chat_auto_reply(contact)
        instr_match = re.search('([a-zA-Z0-9_ ]+?)\\s+(?:ke liye|ko)\\s+(?:auto\\s*reply\\s+(?:on\\s+karo|on\\s+kar\\s+do)|auto-reply)\\s*(?:with\\s+instruction|saying|ki|me\\s+bolna|me\\s+bol\\s+dena)[:\\s]+(.+)', raw_q, re.IGNORECASE)
        if instr_match:
            c = instr_match.group(1).strip().title()
            instr = instr_match.group(2).strip().rstrip('.')
            return self.rules_manager.set_chat_rule(c, mode='auto_reply', instruction=instr, enabled=True)
        dur_match = re.search('([a-zA-Z0-9_ ]+?)\\s+ke\\s+liye\\s+(\\d+)\\s*(hour|hours|hr|hrs|minute|minutes|min|mins|ghante|ghanta)\\s+ke\\s+liye\\s+auto\\s*reply\\s+(?:on\\s+karo|on\\s+kar\\s+do)', q, re.IGNORECASE)
        if dur_match:
            c = dur_match.group(1).strip().title()
            val = int(dur_match.group(2))
            unit = dur_match.group(3).lower()
            secs = val * 3600 if 'hour' in unit or 'hr' in unit or 'ghant' in unit else val * 60
            return self.rules_manager.set_chat_rule(c, mode='auto_reply', duration_seconds=secs, enabled=True)
        ar_patterns = ['(?:turn on auto reply for|turn on auto-reply for|enable auto reply for|auto reply to|auto-reply to|auto reply for)\\s+([a-zA-Z0-9_ ]+)', '(?:reply to|keep replying to|automatically reply to)\\s+([a-zA-Z0-9_ ]+?)(?:\\s+automatically|\\s+for me|\\s+yourself|$)', '([a-zA-Z0-9_ ]+?)\\s+(?:ke liye auto reply on kar do|ke liye auto reply on karo|ke liye auto-reply on kar do|ka auto reply on kar do|ka auto reply on karo|ko auto reply on kar do|ke messages ka auto-reply on kar do|ke messages ka auto reply on kar do)', '([a-zA-Z0-9_ ]+?)\\s+(?:ke messages ka reply tum khud karte rehna|ke messages tum khud handle karna|ko automatically reply karna|ko khud reply kar dena)']
        for pat in ar_patterns:
            m = re.search(pat, q)
            if m:
                contact = m.group(1).strip().title()
                if contact:
                    return self.rules_manager.set_chat_rule(contact, mode='auto_reply', enabled=True)
        watch_match = re.search("(?:watch|keep an eye on|tell me whenever)\\s+([a-zA-Z0-9_ ]+?)(?:'s messages|\\s+chat|\\s+messages|$)", q)
        if watch_match:
            contact = watch_match.group(1).strip().title()
            if contact:
                return self.rules_manager.set_chat_rule(contact, mode='notify', enabled=True)

    def _record_activity(self, event: NormalizedEvent, status: str, reply: str='', note: str=''):
        with self._lock:
            entry = {'id': event.event_id, 'sender': event.sender, 'content': event.content, 'has_preview': event.has_preview, 'status': status, 'reply': reply, 'note': note, 'time': time.strftime('%H:%M:%S')}
            self._recent_activities.append(entry)
            if len(self._recent_activities) > 50:
                self._recent_activities = self._recent_activities[-50:]

    def get_recent_activities(self) -> list:
        with self._lock:
            return list(self._recent_activities)


_engine_instance: Optional[EventEngine] = None
_engine_lock = threading.Lock()

def get_event_engine() -> EventEngine:
    global _engine_instance
    with _engine_lock:
        if _engine_instance is None:
            _engine_instance = EventEngine()
        return _engine_instance

