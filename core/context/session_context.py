'''
core/context/session_context.py — Centralized session state, VoiceState machine, and context management.
'''

import asyncio
import queue
import threading
import time
from collections import deque
from typing import (Dict, Optional, Set, Any, List)
import logging
from shared.constants import VoiceStates, GLOW_STATE_MAP
log = logging.getLogger('Core.Context.Session')

class VoiceState:
    STANDBY = 'STANDBY'
    IDLE = 'STANDBY'
    WAKE_WORD_DETECTED = 'WAKE_WORD_DETECTED'
    WAKE_DETECTED = 'WAKE_WORD_DETECTED'
    WAKE_WORD = 'WAKE_WORD_DETECTED'
    ACTIVATED = 'ACTIVATED'
    GREETING = 'GREETING'
    LISTENING = 'LISTENING'
    USER_SPEAKING = 'USER_SPEAKING'
    PROCESSING = 'PROCESSING'
    TOOL_EXECUTING = 'TOOL_EXECUTING'
    TOOL_EXECUTION = 'TOOL_EXECUTING'
    ASSISTANT_THINKING = 'ASSISTANT_THINKING'
    AI_RESPONDING = 'AI_RESPONDING'
    RESPONDING = 'AI_RESPONDING'
    RESPONSE = 'AI_RESPONDING'
    TTS_PLAYING = 'TTS_PLAYING'
    PLAYBACK = 'TTS_PLAYING'
    ASSISTANT_SPEAKING = 'TTS_PLAYING'
    SPEAKING = 'TTS_PLAYING'
    INTERRUPTED = 'INTERRUPTED'
    RETURN_TO_IDLE = 'STANDBY'
    TIMEOUT = 'TIMEOUT'
    BRIEFING = 'BRIEFING'
    TEACHING_MODE = 'TEACHING_MODE'
    WAITING_FOR_CONFIRMATION = 'WAITING_FOR_CONFIRMATION'
    GEMINI_CONNECTING = 'GEMINI_CONNECTING'
    CONNECTING = 'CONNECTING'
    DISCONNECTED = 'DISCONNECTED'
    EVENT_ALERT_ACTIVE = 'EVENT_ALERT_ACTIVE'
    WAIT_FOR_USER_RESPONSE = 'WAIT_FOR_USER_RESPONSE'
    AUTO_REPLY_PROCESSING = 'AUTO_REPLY_PROCESSING'
    ERROR = 'ERROR'
    STOPPING = 'STOPPING'
    STOPPED = 'STOPPED'

class EngineSession:
    '''
    Encapsulates all runtime state, audio streams, websockets, and queues
    for an assistant engine session.
    '''

    def __init__(self, session_id: str='default'):
        self.session_id = session_id
        self.mic_instance = None
        self.speaker_instance = None
        self.wake_detector = None
        self.mic_paused = False
        self.gemini_session = None
        self.session_loop = None
        self.session_started = False
        self.runtime_session_started = False
        self.is_connecting_gemini = False
        self.gemini_ready = False
        self.ws_server_started = False
        self.drain_task_started = False
        self.ws_port = None
        self.pending_text = ''
        self.tool_executing = False
        self.tool_cancel_flag = threading.Event()
        self.ui_text_queue = queue.Queue()
        self.emit_queue = queue.Queue(maxsize=0)
        self.priority_emit_queue = queue.Queue(maxsize=500)
        self.greeting_done = False
        self.briefing_state = 'NOT_STARTED'
        self.ui_ready = False
        self.edge_glow_state = 'standby'
        self.assistant_turn_active = False
        self.turn_complete_received = False
        self._speaker_idle_since = 0.0
        self.gate_echo_guard_until = 0.0
        self.last_interaction_time = time.time()
        self.last_user_speech_time = time.time()
        self.user_speech_start_time = time.time()
        self.last_gemini_utterance_time = time.time()
        self.is_in_standby = False
        self.standby_wake_event = threading.Event()
        import os
        try:
            self.inactivity_timeout_s = float(os.getenv('STANDBY_INACTIVITY_TIMEOUT_SECONDS', os.getenv('STANDBY_TIMEOUT_S', '10.0')))
        except Exception:
            self.inactivity_timeout_s = 10.0
        self.is_wake_word_reconnect = False
        self.system_state = VoiceState.STANDBY
        self.voice_state = VoiceState.STANDBY
        self.user_speech_energy_start_time = 0.0
        self.user_speech_start_capture_time = 0.0
        self.user_speech_start_vad_time = 0.0
        self.user_speech_sent_complete_time = 0.0
        self.user_speech_end_time = 0.0
        self.user_speech_gemini_response_time = 0.0
        self.session_resumption_handle = None
        self.active_event_context = None
        self.event_interaction_active = False
        self.event_interaction_expiry = 0.0
        self.is_proactive_event_wake = False
        self.proactive_alert_prompt = None
        self.whatsapp_event_engine = None
        self.connected_clients = set()
        self.ui_clients = set()
        self.ws_locks = {}
        self.history = []
        self.last_mouth_emit = 0.0
        self.last_transcript_emit = 0.0
        self.current_task_goal = ''
        self.current_task_step_index = 0
        self.current_task_history = []
        self.last_user_request = ''
        self.task_last_activity_time = 0.0
        self.task_poke_count = 0

    def transition_to(self, new_state: str, reason: str='') -> None:
        '''Deterministic Voice State Machine transition with logging and Edge Glow synchronization.'''

        old_state = self.system_state
        if old_state != new_state:
            self.system_state = new_state
            self.voice_state = new_state
            reason_suffix = f' ({reason})' if reason else ''
            log.info(f'[STATE] {old_state} -> {new_state}{reason_suffix}')
            try:
                from core.bridge.emitters import safe_bridge_emit
                glow_st = GLOW_STATE_MAP.get(new_state, 'standby')
                if glow_st:
                    self.edge_glow_state = glow_st
                    safe_bridge_emit('edgeGlowState', glow_st)
                safe_bridge_emit('voiceState', new_state)
                return
            except Exception:
                pass

    def add_client(self, ws: Any, is_ui: bool=False) -> None:
        self.connected_clients.add(ws)
        if is_ui:
            self.ui_clients.add(ws)

    def remove_client(self, ws: Any) -> None:
        self.connected_clients.discard(ws)
        self.ui_clients.discard(ws)
        self.ws_locks.pop(ws, None)

    def get_ws_lock(self, ws: Any) -> asyncio.Lock:
        if ws not in self.ws_locks:
            self.ws_locks[ws] = asyncio.Lock()
        return self.ws_locks[ws]

    def remove_ws_lock(self, ws: Any) -> None:
        self.ws_locks.pop(ws, None)

    def append_history(self, role: str, content: str, ts: Optional[str]=None, limit: int=100) -> None:
        if ts is None:
            ts = time.strftime('%Y-%m-%d %H:%M:%S')
        self.history.append({'role': role, 'content': content, 'timestamp': ts})
        if len(self.history) > limit:
            self.history = self.history[-limit:]

    def reset_session_history(self) -> None:
        self.history.clear()

    def has_active_task(self) -> bool:
        '''Returns True if a user task is currently active or in-progress.'''

        return bool(self.current_task_goal and self.current_task_goal.strip())

    def start_task(self, goal: str) -> None:
        '''Initializes a new multi-step closed-loop user task.'''

        clean_goal = (goal or '').strip()
        if clean_goal and len(clean_goal.split()) <= 4:
            clean_low = clean_goal.lower()
            if any((w in clean_low for w in ('खोलो', 'kholo', 'theek', 'haan', 'kar do', 'kardo', 'open', 'continue', 'ha', 'yes', 'proceed'))) and self.last_user_request and self.last_user_request != clean_goal:
                log.info(f"🎯 [TASK GOAL RESOLUTION] Resolving affirmative continuation '{clean_goal}' to overarching goal: '{self.last_user_request}'")
                clean_goal = self.last_user_request
        self.current_task_goal = clean_goal
        self.current_task_step_index = 0
        self.current_task_history.clear()
        self.task_last_activity_time = time.time()
        self.task_poke_count = 0
        log.info(f"🎯 [SESSION TASK START] New user task initialized: '{self.current_task_goal}'")

    def advance_task_step(self, step_summary: str, verified: bool=False, evidence: str='') -> int:
        '''Advances and records a step in the active task.'''

        self.current_task_step_index += 1
        self.task_last_activity_time = time.time()
        self.task_poke_count = 0
        self.current_task_history.append({'step_index': self.current_task_step_index, 'summary': step_summary, 'verified': verified, 'evidence': evidence, 'timestamp': time.time()})
        log.info(f'📍 [SESSION TASK STEP] Step {self.current_task_step_index}: {step_summary} | Verified: {verified}')
        return self.current_task_step_index

    def clear_task(self) -> None:
        '''Marks active task as verified and clears session task state.'''

        if self.current_task_goal:
            log.info(f"🏁 [SESSION TASK COMPLETE] Task '{self.current_task_goal}' marked finished after {self.current_task_step_index} step(s).")
        self.current_task_goal = ''
        self.current_task_step_index = 0
        self.current_task_history.clear()
        self.task_last_activity_time = 0.0
        self.task_poke_count = 0

    def reset(self) -> None:
        self.voice_state = VoiceState.STANDBY
        self.system_state = VoiceState.STANDBY
        self.is_in_standby = True
        self.gemini_ready = False
        self.assistant_turn_active = False
        self.turn_complete_received = True
        self.tool_executing = False
        self.briefing_state = 'NOT_STARTED'
        self.last_interaction_time = time.time()
        self.history.clear()
        self.clear_task()


_sessions: Dict[str, EngineSession] = {}
_session_lock = threading.Lock()

def get_session(session_id: str='default') -> EngineSession:
    with _session_lock:
        if session_id not in _sessions:
            _sessions[session_id] = EngineSession(session_id)
        return _sessions[session_id]

def reset_session(session_id: str='default') -> EngineSession:
    with _session_lock:
        sess = EngineSession(session_id)
        _sessions[session_id] = sess
        return sess

class SessionContextManager:
    '''Context manager for structured EngineSession operations.'''

    def __init__(self, session_id: str='default'):
        self.session_id = session_id
        self.session = None

    def __enter__(self) -> EngineSession:
        self.session = get_session(self.session_id)
        return self.session

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


