'''
core/ai/gemini_live.py — Bidirectional Gemini Live WebSocket session & real-time audio pipeline.
'''

import os
import re
import time
import json
import base64
import asyncio
import logging
from datetime import datetime
from typing import (Optional, Any, Callable)
import websockets
from shared.constants import (SILENT_PCM_40MS, GEMINI_OUTPUT_SAMPLE_RATE, DEFAULT_SAMPLE_RATE)
from core.bridge.emitters import safe_bridge_emit, async_bridge_emit
from core.ai.tools_runner import run_tools_background
from core.context.session_context import get_session, VoiceState
from core.logging.latency_tracker import LatencyTracker
from core.tools.executor import extract_all_tools, is_silent
log = logging.getLogger('Core.AI.GeminiLive')
RECV_TIMEOUT_S = 90.0
MIC_REENABLE_DELAY_S = 0.6

def merge_transcripts(old_text: str, new_text: str) -> str:
    '''Merges overlapping streaming STT transcript fragments while strictly preserving word spacing.'''

    old = old_text.strip()
    new = new_text.strip()
    if not old:
        return new
    if not new:
        return old
    if new.startswith(old):
        return new
    if old.startswith(new):
        return old
    max_ov = min(len(old), len(new))
    for i in range(max_ov, 0, -1):
        if old.endswith(new[:i]):
            tail = new[i:]
            if tail and not tail.startswith((' ', '.', ',', '!', '?', ':', ';', "'", ')', ']', '-')) and not old.endswith((' ', '-', '/')):
                return old + ' ' + tail
            return old + tail
    return old + ' ' + new

def has_json_plan_in_text(text: str) -> bool:
    '''
    Checks whether text contains a COMPLETE, syntactically valid TaskPlan or RecedingHorizonPlan JSON block.
    Returns True ONLY if a complete JSON dictionary with plan keys can be extracted and parsed.
    This prevents premature triggering on incomplete streaming tokens.
    '''

    if not text or '{' not in text or '}' not in text:
        return False
    from core.task_orchestrator.validator import PlanValidator
    d = PlanValidator._extract_balanced_json(text)
    if d and isinstance(d, dict):
        return any((k in d for k in ('steps', 'actions', 'task_id', 'tool', 'goal', 'main_goal')))
    return False

class GeminiSession:
    '''
    Manages live bidirectional audio/text communication with Google Gemini Live API.
    '''

    ''
    ''
    ''
    def __init__(self, gemini_ws, speaker: Any, mic: Any, loop: asyncio.AbstractEventLoop, latency_tracker: Optional[LatencyTracker]=None, product_name: str='MJ', greeting_trigger: Optional[Any]=None):
        self.gemini_ws = gemini_ws
        self.speaker = speaker
        self.mic = mic
        self.loop = loop
        self.latency_tracker = latency_tracker
        self.product_name = product_name
        self.greeting_trigger = greeting_trigger
        self.send_lock = asyncio.Lock()
        self.setup_complete = asyncio.Event()
        self._is_closed = False
        session = get_session()
        session.assistant_turn_active = False
        session.turn_complete_received = False
        session.gate_echo_guard_until = 0.0
        session.last_interaction_time = time.time()
        session.last_gemini_utterance_time = time.time()

    def _is_ws_open(self, ws) -> bool:
        if self._is_closed or ws is None or getattr(ws, 'closed', False):
            return False
        st = getattr(ws, 'state', None)
        if st is not None:
            name = getattr(st, 'name', str(st)).upper()
            return name == 'OPEN' or st == 1 or 'OPEN' in str(st).upper()
        return True

    def close(self):
        '''Cleanly terminates the Gemini Live WebSocket session and cancels background streaming.'''

        self._is_closed = True
        try:
            from core.perception.screen_monitor import get_screen_monitor
            get_screen_monitor().pause()
        except Exception:
            pass
        try:
            if self.gemini_ws:
                if not getattr(self.gemini_ws, 'closed', False):
                    pass
            try:
                curr_loop = self.loop or asyncio.get_running_loop()
            except RuntimeError:
                curr_loop = self.loop
            else:
                if curr_loop:
                    if curr_loop.is_running():
                        asyncio.run_coroutine_threadsafe(self.gemini_ws.close(), curr_loop)
        except Exception as e:
            log.debug(f'GeminiSession close note: {e}')

    async def safe_send(self, msg: str):
        try:
            if self.gemini_ws:
                if self._is_ws_open(self.gemini_ws):
                    async with self.send_lock:
                        await self.gemini_ws.send(msg)
                    return
                return
        except Exception as e:
            log.warning(f'safe_send error: {e}')

    async def send_text(self, text: str):
        '''Send explicit text input to Gemini.'''

        if not text:
            return
        payload = {'client_content': {'turns': [{'role': 'user', 'parts': [{'text': text}]}], 'turn_complete': True}}
        await self.safe_send(json.dumps(payload))

    async def handle_nova_actionable_request(self, user_request: str):
        '''Executes end-to-end task orchestration workflow for Nova.'''

        from core.task_orchestrator import get_task_orchestration_engine
        from core.tools.common.briefing import get_target_user_name
        engine = get_task_orchestration_engine()
        safe_bridge_emit('transcriptUpdate', 'user', user_request, 'append')
        safe_bridge_emit('transcriptUpdate', '', '', 'finalize')
        report, final_resp = await engine.execute_task(user_request, honorific=os.getenv('HONORIFIC', 'Sir'), voice_name=os.getenv('VOICE_NAME', 'Charon'), language=os.getenv('LAN', 'Hinglish'))
        safe_bridge_emit('transcriptUpdate', 'assistant', final_resp, 'append')
        safe_bridge_emit('transcriptUpdate', '', '', 'finalize')
        if self._is_ws_open(self.gemini_ws):
            user_target = get_target_user_name('Nova')
            await self.send_text(f"[TASK COMPLETE: {report.task_id}] Goal: '{report.goal}'. Status: {report.status.value}. Spoken outcome: '{final_resp}'")

    async def audio_sender(self):
        '''Continuous audio frame streaming from MicCapture to Gemini.'''

        session = get_session()
        while self._is_ws_open(self.gemini_ws):
            try:
                if not session.ui_text_queue.empty():
                    user_text = session.ui_text_queue.get_nowait()
                    if user_text:
                        log.info(f'💬 [UI Text Message] {user_text}')
                        session.last_interaction_time = time.time()
                        if self.product_name.upper() == 'NOVA':
                            from core.task_orchestrator import get_task_orchestration_engine
                            engine = get_task_orchestration_engine()
                            if engine.is_actionable_request(user_text):
                                log.info(f"⚡ [NOVA UI TEXT] Directing Nova on live session to execute: '{user_text}'")
                                session.start_task(user_text)
                                directive = f"[USER REQUEST - NEW TASK]: {user_text}\nMain Goal: '{user_text}'\nInstruction: Inspect the current screen and output Step 1 ONLY (e.g. [TOOL:press_key:win] or [TOOL:click:...])! DO NOT bundle multiple steps (e.g. never chain type + enter). The system will execute Step 1, perform screen analysis, and send you the verification flag so you can determine Step 2."
                                await self.send_text(directive)
                                continue
                        await self.send_text(user_text)

                try:
                    frame = await asyncio.wait_for(self.mic.get_frame(), timeout=0.05)
                except asyncio.TimeoutError:
                    frame = None
                if frame:
                    if getattr(session, 'mic_paused', False):
                        await asyncio.sleep(0.01)
                        continue
                    now = time.time()
                    is_speaking = session.assistant_turn_active or (self.speaker and self.speaker.is_active())
                    is_echo_guarded = now < getattr(session, 'gate_echo_guard_until', 0.0)
                    if is_speaking or is_echo_guarded:
                        await asyncio.sleep(0.02)
                        continue
                    b64_audio = base64.b64encode(frame).decode('utf-8')
                    msg = {'realtime_input': {'media_chunks': [{'mime_type': 'audio/pcm', 'data': b64_audio}]}}
                    await self.safe_send(json.dumps(msg))
                else:
                    await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                return
            except Exception as e:
                log.warning(f'audio_sender loop note: {e}')
                await asyncio.sleep(0.02)

    async def video_sender(self):
        '''Continuously streams live screen frames from ScreenMonitor to Gemini Live WebSocket.'''

        try:
            from core.perception.screen_monitor import get_screen_monitor
            monitor = get_screen_monitor()
            if not monitor.enabled:
                monitor.start()
        except Exception as e:
            log.warning(f'Note starting screen monitor for video_sender: {e}')
        log.info(f'🖥️ [GEMINI LIVE] Real-time visual screen stream active for [{self.product_name}].')
        while self._is_ws_open(self.gemini_ws):
            try:
                if monitor.enabled:
                    if monitor.frame_queue.empty():
                        await asyncio.sleep(0.15)
                        continue
            except asyncio.CancelledError:
                return
                try:
                    b64_jpeg = await asyncio.to_thread(monitor.frame_queue.get)
                    if not b64_jpeg:
                        continue
                except asyncio.CancelledError:
                    return
                except Exception as e:
                    log.debug(f'video_sender loop note: {e}')
                    await asyncio.sleep(0.3)
            except Exception as e:
                log.debug(f'video_sender loop note: {e}')
                await asyncio.sleep(0.3)
            try:
                msg = {'realtime_input': {'media_chunks': [{'mime_type': 'image/jpeg', 'data': b64_jpeg}]}}
                await self.safe_send(json.dumps(msg))
            except asyncio.CancelledError:
                return
            except Exception as e:
                log.debug(f'video_sender loop note: {e}')
                await asyncio.sleep(0.3)

    async def audio_receiver(self):
        '''Continuous receiver for Gemini Live response tokens, audio chunks, and tool tags.'''

        session = get_session()
        accumulated_text = ''
        user_turn_buffer = ''
        user_transcript_rendered = False
        current_turn_tools = []
        current_turn_plan_executed = False
        turn_is_suppressed = False
        try:
            pass
        except asyncio.CancelledError:
            pass
        except Exception as ex:
            log.warning(f'audio_receiver exception: {ex}')
        async for raw_msg in self.gemini_ws:
            try:
                try:
                    data = json.loads(raw_msg)
                except Exception:
                    continue
                else:
                    if 'setupComplete' in data:
                        self.setup_complete.set()
                        session.gemini_ready = True
                        log.info('⚡ [GEMINI LIVE] Setup completed and ready.')
                        if not session.greeting_done:
                            session.greeting_done = True
                            session.transition_to(VoiceState.GREETING, reason='Initial startup greeting trigger')
            except asyncio.CancelledError:
                break
            except Exception as ex:
                log.warning(f'audio_receiver exception: {ex}')
                break
            server_content = data.get('serverContent', {})
            user_stt = (server_content.get('inputTranscription') or server_content.get('inputAudioTranscription') or {}).get('text')
            if user_stt and str(user_stt).strip():
                user_turn_buffer = merge_transcripts(user_turn_buffer, str(user_stt).strip())
                current_turn_plan_executed = False
                session.last_user_request = user_turn_buffer.strip()
                u_low = str(user_stt).strip().lower()
                if any((stop_word in u_low for stop_word in ('stop', 'cancel', 'abort', 'ruk jao', 'wait', 'nova wait'))):
                    session.tool_cancel_flag.set()
                    log.info('🛑 [VOICE CANCEL] User voice interrupt detected: setting tool_cancel_flag.')
            asst_stt = (server_content.get('outputTranscription') or server_content.get('outputAudioTranscription') or {}).get('text')
            if asst_stt and str(asst_stt).strip():
                clean_stt = str(asst_stt).strip()
                if re.search('\\[TOOL\\s*:[^\\]]*$', accumulated_text, re.IGNORECASE):
                    accumulated_text = re.sub('(\\[TOOL\\s*:[^\\]\\r\\n]+)$', '\\1]', accumulated_text)
                accumulated_text = merge_transcripts(accumulated_text, clean_stt)
                if re.search('\\[(?:NOT_ADDRESSED|NOT_DIRECTED|SILENT|IGNORE)\\]', accumulated_text, re.IGNORECASE):
                    turn_is_suppressed = True
                    if self.speaker and hasattr(self.speaker, 'clear'):
                        self.speaker.clear()
                    current_turn_tools.clear()
                    log.info('🤫 [SELF-AWARENESS] Gemini flagged speech as [NOT_ADDRESSED] in output transcription. Suppressing voice & tools.')
                    safe_bridge_emit('directednessState', {'addressed': False, 'status': 'staying_quiet', 'reason': 'Not addressed to assistant'})
                if not turn_is_suppressed:
                    tools = extract_all_tools(accumulated_text, allow_unclosed=False)
                    has_json_plan = has_json_plan_in_text(accumulated_text)
            model_turn = server_content.get('modelTurn', {})
            parts = model_turn.get('parts', [])
            has_assistant_content = bool(asst_stt or parts or server_content.get('turnComplete'))
            if has_assistant_content and not user_transcript_rendered and not turn_is_suppressed:
                if user_turn_buffer.strip():
                    u_clean = user_turn_buffer.strip()
                    safe_bridge_emit('transcriptUpdate', 'user', u_clean, 'append')
                    from core.memory.memory_manager import append_memory_turn
                    append_memory_turn('user', u_clean, self.product_name)
                user_transcript_rendered = True
            txt = ''
            for part in parts:
                inline_data = part.get('inlineData', {})
                if inline_data.get('mimeType', '').startswith('audio/'):
                    raw_pcm = base64.b64decode(inline_data.get('data', ''))
                    if raw_pcm and not turn_is_suppressed:
                        if not session.assistant_turn_active:
                            session.assistant_turn_active = True
                            if self.latency_tracker:
                                self.latency_tracker.mark_first_byte()
                            session.transition_to(VoiceState.AI_RESPONDING, reason='first model audio chunk')
                        if self.speaker:
                            self.speaker.play(raw_pcm)
                txt = part.get('text', '')
                if not txt:
                    pass
            pass  # fixed stray outer continue
            if asst_stt and asst_stt in accumulated_text and txt in asst_stt:
                pass
            elif accumulated_text and not accumulated_text[-1].isspace() and not txt.startswith((' ', '.', ',', '!', '?', ':', ';', "'", ')', ']', '-')):
                accumulated_text += ' ' + txt
            else:
                accumulated_text += txt
            if re.search('\\[(?:NOT_ADDRESSED|NOT_DIRECTED|SILENT|IGNORE)\\]', accumulated_text, re.IGNORECASE):
                turn_is_suppressed = True
                if self.speaker and hasattr(self.speaker, 'clear'):
                    self.speaker.clear()
                current_turn_tools.clear()
                log.info('🤫 [SELF-AWARENESS] Gemini marked turn as [NOT_ADDRESSED] in text parts. Staying quiet.')
                safe_bridge_emit('directednessState', {'addressed': False, 'status': 'staying_quiet', 'reason': 'Not addressed to assistant'})
            if turn_is_suppressed:
                continue
            tools = extract_all_tools(accumulated_text, allow_unclosed=False)
            has_json_plan = has_json_plan_in_text(accumulated_text)
            try:
                new_tools = [t for t in tools if t not in current_turn_tools]
                if (new_tools or has_json_plan and not current_turn_plan_executed) and not session.tool_executing:
                    if new_tools:
                        current_turn_tools.extend(new_tools)
                    if has_json_plan:
                        current_turn_plan_executed = True
                    log.info(f'🛠️ [GEMINI LIVE] Detected tool call(s) / plan in output stream: tools={new_tools}, has_json_plan={has_json_plan}')
                    asyncio.create_task(run_tools_background(new_tools, accumulated_text, self))
            except asyncio.CancelledError:
                break
            except Exception as ex:
                log.warning(f'audio_receiver exception: {ex}')
                try:
                    new_tools = [t for t in tools if t not in current_turn_tools]
                    if not new_tools:
                        if not has_json_plan:
                            continue
                        if current_turn_plan_executed:
                            continue
                except asyncio.CancelledError:
                    pass
                except Exception as ex:
                    log.warning(f'audio_receiver exception: {ex}')
                break
            try:
                if session.tool_executing:
                    continue
            except asyncio.CancelledError:
                break
            except Exception as ex:
                log.warning(f'audio_receiver exception: {ex}')
                break
            if accumulated_text and not turn_is_suppressed:
                clean_display = re.sub('\\[(?:NOT_ADDRESSED|NOT_DIRECTED|SILENT|IGNORE)\\]', '', accumulated_text, flags=re.IGNORECASE)
                clean_display = re.sub('\\[TOOL\\s*:\\s*.*?\\]', '', clean_display, flags=re.IGNORECASE | re.DOTALL)
                clean_display = re.sub('\\[TOOL\\s*:[^\\]]*\\]?', '', clean_display, flags=re.IGNORECASE | re.DOTALL)
                clean_display = re.sub('```(?:json)?\\s*\\{[\\s\\S]*?\\}\\s*```', '', clean_display, flags=re.DOTALL)
                clean_display = re.sub('\\{\\s*"task_id"[\\s\\S]*?\\}', '', clean_display, flags=re.DOTALL).strip()
                if clean_display:
                    safe_bridge_emit('transcriptUpdate', 'assistant', clean_display, 'append')
            if not server_content.get('turnComplete'):
                continue
            tools = extract_all_tools(accumulated_text)
            has_json_plan = has_json_plan_in_text(accumulated_text)
            if not turn_is_suppressed:
                safe_bridge_emit('transcriptUpdate', '', '', 'finalize')
            session.assistant_turn_active = False
            accumulated_text = ''
            continue
        session.assistant_turn_active = False
        if session.gemini_session is self:
            session.gemini_ready = False


# WARNING: Decompyle incomplete
