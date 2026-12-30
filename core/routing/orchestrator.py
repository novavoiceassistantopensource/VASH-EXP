"""
core/routing/orchestrator.py — Unified Session Orchestration, Background Lifecycle Management, and Bridge Server.
"""

import os
import json
import time
import socket
import asyncio
import logging
import threading
import websockets
from typing import Optional, Any

from shared.constants import DEFAULT_WS_PORT, GEMINI_OUTPUT_SAMPLE_RATE, DEFAULT_SAMPLE_RATE
from core.config import get_gemini_config
from core.voice.speaker import Speaker
from core.voice.capture import MicCapture
from core.voice.wake_word import WakeWordDetector
from core.ai.gemini_live import GeminiSession
from core.bridge.emitters import safe_bridge_emit, async_bridge_emit, drain_emit_queue
from core.bridge.ws_handler import handle_ws_client
from core.context.session_context import get_session, VoiceState
from core.logging.latency_tracker import LatencyTracker, get_latency_tracker

log = logging.getLogger("Core.Routing.Orchestrator")

def resolve_best_host(hostname: str = "generativelanguage.googleapis.com", port: int = 443) -> Optional[str]:
    """Finds fastest responsive IP to eliminate DNS timeouts on Windows dual-stack networks."""
    try:
        res = socket.getaddrinfo(hostname, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
        if res:
            for r in res:
                fam = r[0]
                ip = r[4][0]
                s = socket.socket(fam, socket.SOCK_STREAM)
                s.settimeout(0.8)
                try:
                    s.connect((ip, port))
                    s.close()
                    return ip
                except Exception:
                    s.close()
    except Exception:
        pass
    return None

class PlatformOrchestrator:
    """
    Coordinates hardware audio devices, Gemini Live sessions, and UI WebSocket bridge.
    """
    def __init__(self, product_config: Any):
        self.product_config = product_config
        self.product_name = getattr(product_config, "name", "MJ")
        self.system_prompt = getattr(product_config, "system_prompt", "")
        self.latency_tracker = get_latency_tracker()
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._is_running = False

    async def start_ws_server(self, port: int = DEFAULT_WS_PORT):
        """Starts WebSocket bridge server for UI communication."""
        session = get_session()
        session.ws_port = port

        async def _client_wrapper(ws):
            await handle_ws_client(
                ws=ws,
                product_name=self.product_name,
                latency_tracker=self.latency_tracker,
                trigger_live_reconnect=self.reconnect_gemini,
                start_background_fn=self.start_runtime_session
            )

        try:
            server = await websockets.serve(_client_wrapper, "127.0.0.1", port)
            session.ws_server_started = True
            log.info(f"🌐 [WebSocket Server] Running at ws://127.0.0.1:{port}")
            return server
        except Exception as e:
            log.warning(f"Could not bind to port {port}: {e}. Trying auto-port...")
            from shared.utils import find_free_port
            free_p = find_free_port(port + 1)
            server = await websockets.serve(_client_wrapper, "127.0.0.1", free_p)
            session.ws_port = free_p
            session.ws_server_started = True
            log.info(f"🌐 [WebSocket Server] Running at ws://127.0.0.1:{free_p}")
            return server

    def start_voice_pipeline(self):
        """Initializes speaker, microphone, and offline Vosk wake detector hardware instances."""
        session = get_session()
        if session.speaker_instance is None:
            session.speaker_instance = Speaker(latency_tracker=self.latency_tracker)
        if session.mic_instance is None:
            session.mic_instance = MicCapture(
                loop=self.loop,
                speaker=session.speaker_instance,
                latency_tracker=self.latency_tracker
            )
            session.mic_instance.start()
        if session.wake_detector is None:
            session.wake_detector = WakeWordDetector(
                product_name=self.product_name,
                sample_rate=DEFAULT_SAMPLE_RATE
            )

    async def connect_gemini(self) -> bool:
        """Connects to Gemini Live API with active product system instruction."""
        session = get_session()

        # If an active Gemini Live session is already running and connected, reuse it
        if session.gemini_session:
            if hasattr(session.gemini_session, "_is_ws_open") and session.gemini_session._is_ws_open(session.gemini_session.gemini_ws):
                log.info("⚡ [Gemini Live] Already connected and session is active. Reusing existing session.")
                return True

        if getattr(session, "is_connecting_gemini", False):
            log.info("⚡ [Gemini Live] Connection already in progress. Skipping concurrent attempt.")
            return False

        gem_cfg = get_gemini_config(self.product_name)
        api_key = gem_cfg.get("api_key")
        if not api_key:
            log.warning("No Google API Key configured. Assistant running in local offline mode.")
            return False

        session.is_connecting_gemini = True
        try:
            # Terminate any dead / previous session cleanly
            if session.gemini_session:
                try:
                    log.info("⚡ [Gemini Live] Closing previous Gemini session before connecting...")
                    session.gemini_session.close()
                except Exception as c_err:
                    log.debug(f"Previous session close note: {c_err}")
                session.gemini_session = None

            model_name = gem_cfg.get("model", "gemini-2.5-flash-native-audio-preview-12-2025").strip()
            if not model_name:
                model_name = "gemini-2.5-flash-native-audio-preview-12-2025"
            
            model_path = model_name if model_name.startswith("models/") else f"models/{model_name}"
            p_clean = self.product_name.lower()
            if p_clean == "nova":
                voice_name = getattr(self.product_config, "default_voice", None) or "Charon"
            elif p_clean == "eleven":
                voice_name = getattr(self.product_config, "default_voice", None) or "Kore"
            else:
                voice_name = getattr(self.product_config, "default_voice", None) or "Aoede"
            
            # Ensure system prompt is freshly aligned with product config
            if hasattr(self.product_config, "system_prompt") and self.product_config.system_prompt:
                self.system_prompt = self.product_config.system_prompt
            uri = (
                "wss://generativelanguage.googleapis.com/ws/"
                "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
                f"?key={api_key}"
            )

            log.info(f"⚡ [Gemini Live] Connecting to {model_path} (Voice: {voice_name})...")
            ws = await websockets.connect(
                uri,
                max_size=15_000_000,
                ping_interval=None,
                open_timeout=15.0
            )

            # Send Setup Payload
            setup_msg = {
                "setup": {
                    "model": model_path,
                    "generation_config": {
                        "response_modalities": ["AUDIO"],
                        "thinking_config": {"thinking_budget": 0},
                        "speech_config": {
                            "voice_config": {
                                "prebuilt_voice_config": {
                                    "voice_name": voice_name
                                }
                            }
                        }
                    },
                    "inputAudioTranscription": {},
                    "outputAudioTranscription": {},
                    "system_instruction": {
                        "parts": [{"text": self.system_prompt}]
                    }
                }
            }
            await ws.send(json.dumps(setup_msg))

            # Initialize GeminiSession with product greeting trigger
            greeting_trig = getattr(self.product_config, "greeting_trigger", None)
            gemini_session = GeminiSession(
                gemini_ws=ws,
                speaker=session.speaker_instance,
                mic=session.mic_instance,
                loop=self.loop,
                latency_tracker=self.latency_tracker,
                product_name=self.product_name,
                greeting_trigger=greeting_trig
            )
            session.gemini_session = gemini_session

            # Launch sender and receiver coroutines
            asyncio.create_task(gemini_session.audio_sender())
            asyncio.create_task(gemini_session.video_sender())
            asyncio.create_task(gemini_session.audio_receiver())

            log.info("⚡ [Gemini Live] Session established.")
            from core.bridge.emitters import safe_bridge_emit
            safe_bridge_emit("geminiStatus", True)
            safe_bridge_emit("networkState", "connected")
            safe_bridge_emit("edgeGlowState", "active")
            return True

        except Exception as e:
            log.error(f"Gemini Live connection failed: {e}")
            from core.bridge.emitters import safe_bridge_emit
            safe_bridge_emit("geminiStatus", False)
            safe_bridge_emit("networkState", "disconnected")
            return False
        finally:
            session.is_connecting_gemini = False

    async def reconnect_gemini(self, reason: str = ""):
        log.info(f"🔄 Reconnecting Gemini Live ({reason})...")
        session = get_session()
        if session.gemini_session:
            try:
                session.gemini_session.close()
            except Exception:
                pass
            session.gemini_session = None
        await self.connect_gemini()

    async def inactivity_watchdog(self):
        """Monitors user voice inactivity and active task progress."""
        session = get_session()
        while self._is_running:
            await asyncio.sleep(0.5)
            try:
                # 1. Active Task Watchdog: If a task is in progress, check progress every 7 seconds
                has_active_task = bool(
                    getattr(session, "current_task_goal", None)
                    or session.tool_executing
                    or (hasattr(session, "has_active_task") and session.has_active_task())
                )
                is_speaker_busy = bool(getattr(session, "speaker", None) and getattr(session.speaker, "is_playing", False))

                if (
                    has_active_task
                    and session.gemini_ready
                    and not session.assistant_turn_active
                    and not session.tool_executing
                    and not is_speaker_busy
                    and getattr(session, "gemini_session", None)
                ):
                    now = time.time()
                    time_since_last_task_act = now - (session.task_last_activity_time or now)
                    if time_since_last_task_act >= 7.0 and session.task_poke_count < 20:
                        session.task_last_activity_time = now
                        session.task_poke_count += 1
                        log.info(f"⏰ [TASK WATCHDOG] 7s elapsed without goal completion for task '{session.current_task_goal}' (Poke {session.task_poke_count}/20). Checking stage and poking assistant...")
                        asyncio.create_task(self._poke_gemini_task_progress(session))
                        continue

                # 2. Inactivity Watchdog: Only evaluate standby if NO active task is in progress
                # AND recent task activity was not in the last 30 seconds
                recent_task_time = getattr(session, "task_last_activity_time", 0.0)
                is_recent_task = (recent_task_time > 0 and (time.time() - recent_task_time) < 30.0)

                if (
                    session.gemini_ready
                    and not session.assistant_turn_active
                    and not session.tool_executing
                    and not session.is_in_standby
                    and not has_active_task
                    and not is_recent_task
                ):
                    time_since_speech = time.time() - session.last_interaction_time
                    if time_since_speech >= session.inactivity_timeout_s:
                        log.info(f"⏳ [INACTIVITY TIMEOUT] No speech detected for {time_since_speech:.1f}s (threshold: {session.inactivity_timeout_s:.1f}s). Entering Vosk Standby mode.")
                        session.is_in_standby = True
                        session.transition_to(VoiceState.TIMEOUT, reason=f"No speech for {time_since_speech:.1f}s")
                        session.transition_to(VoiceState.STANDBY, reason="Returned to Vosk wake-word standby mode")
                        if session.wake_detector:
                            session.wake_detector.reset()
            except Exception as e:
                log.debug(f"Inactivity watchdog exception: {e}")

    async def _poke_gemini_task_progress(self, session):
        """Captures fresh screen state and pokes Gemini if the active goal is not yet achieved."""
        try:
            from core.task_orchestrator.observer import get_visual_task_observer
            from core.task_orchestrator.executor import is_goal_satisfied_on_screen
            observer = get_visual_task_observer()
            obs = await asyncio.to_thread(observer.capture_observation, False, True)

            goal = session.current_task_goal
            is_satisfied, evidence = is_goal_satisfied_on_screen(goal, obs)
            honorific = os.getenv("HONORIFIC", "Sir")

            if is_satisfied:
                log.info(f"✅ [TASK WATCHDOG] Goal '{goal}' visually confirmed on screen during watchdog check! Clearing task.")
                session.clear_task()
                poke_text = (
                    f"[TASK GOAL VISUALLY VERIFIED ON SCREEN]:\n"
                    f"Screen analysis confirms: Active Application='{obs.active_application}', Window='{obs.current_location}'.\n"
                    f"Evidence: {evidence}.\n"
                    f"Main Goal '{goal}' is FACTUALLY ACHIEVED on screen!\n"
                    f"Confirm completion warmly and politely in voice to {honorific} as Nova."
                )
            else:
                log.info(f"⚠️ [TASK WATCHDOG] Goal '{goal}' NOT yet achieved (Active App: '{obs.active_application}', Window: '{obs.current_location}'). Poking Gemini with current stage...")
                visible_targets_str = "None"
                if obs.visible_targets:
                    t_summaries = []
                    for t in obs.visible_targets[:20]:
                        pos = t.position or {}
                        px, py = pos.get('x', '?'), pos.get('y', '?')
                        t_summaries.append(f"'{t.label}' ({t.type} at {px},{py})")
                    visible_targets_str = ", ".join(t_summaries)

                step_num = getattr(session, "current_task_step_index", 0)
                last_step_desc = "None yet"
                last_step_was_type = False
                if getattr(session, "current_task_history", None):
                    last_h = session.current_task_history[-1]
                    last_step_desc = last_h.get("summary", "None")
                    last_step_was_type = "type" in str(last_step_desc).lower()

                # Check if stuck in Windows Search after typing an app name
                is_search_active = any(
                    s in (obs.active_application or "").lower() or s in (obs.current_location or "").lower()
                    for s in ("search", "searchapp", "searchhost", "startmenu", "startmenuexperiencehost")
                )

                # AUTOPILOT: If assistant is stalled on SearchHost after typing, autonomously execute press_key:enter on poke >= 2
                if session.task_poke_count >= 2 and is_search_active and last_step_was_type:
                    log.info(f"⚡ [TASK WATCHDOG AUTOPILOT] Assistant stalled on SearchHost after typing (Poke {session.task_poke_count}). Autonomously executing press_key:enter to launch the app!")
                    session.task_last_activity_time = time.time()
                    from core.ai.tools_runner import run_tools_background
                    asyncio.create_task(run_tools_background(["press_key:enter"], current_accumulated_text="", gemini_session=session.gemini_session))
                    return

                search_advice_str = ""
                if is_search_active and last_step_was_type:
                    search_advice_str = (
                        f"\n💡 [CRITICAL SEARCH LAUNCH ACTION REQUIRED]:\n"
                        f"You have typed into Windows Search. Windows automatically highlights the Best Match.\n"
                        f"Emit [TOOL:press_key:enter] NOW for Step {step_num + 1} to launch the application!\n"
                    )

                # Check if stuck in WhatsApp during contact selection
                is_whatsapp_active = any(
                    s in (obs.active_application or "").lower() or s in (obs.current_location or "").lower()
                    for s in ("whatsapp",)
                ) or "whatsapp" in (goal or "").lower()

                whatsapp_advice_str = ""
                if is_whatsapp_active and any(w in (goal or "").lower() for w in ("bhejo", "send", "message", "msg")):
                    has_no_results = any(w in (visible_targets_str + " " + evidence).lower() for w in ("no chats", "no contacts", "no messages found", "no results found", "no results"))
                    if has_no_results:
                        if session.task_poke_count >= 2:
                            log.info(f"⚡ [TASK WATCHDOG AUTOPILOT] 0 search results detected in WhatsApp (Poke {session.task_poke_count}). Autonomously clearing corrupted search bar with ctrl+a -> backspace!")
                            session.task_last_activity_time = time.time()
                            from core.ai.tools_runner import run_tools_background
                            asyncio.create_task(run_tools_background(["press_key:ctrl+a", "press_key:backspace"], current_accumulated_text="", gemini_session=session.gemini_session))
                            return

                        whatsapp_advice_str = (
                            f"\n⚠️ [WHATSAPP SEARCH FAILED - 0 CONTACTS FOUND]:\n"
                            f"Screen displays 'No chats, contacts or messages found'. Search bar was corrupted by leftover text!\n"
                            f"DO NOT press down or enter! Emit [TOOL:press_key:ctrl+a] then [TOOL:press_key:backspace] to clear the search bar, then re-type clean contact name!\n"
                        )
                    elif last_step_was_type:
                        if session.task_poke_count >= 2:
                            log.info(f"⚡ [TASK WATCHDOG AUTOPILOT] Assistant stalled in WhatsApp after typing contact (Poke {session.task_poke_count}). Autonomously executing press_key:down to select contact!")
                            session.task_last_activity_time = time.time()
                            from core.ai.tools_runner import run_tools_background
                            asyncio.create_task(run_tools_background(["press_key:down"], current_accumulated_text="", gemini_session=session.gemini_session))
                            return

                        whatsapp_advice_str = (
                            f"\n💡 [CRITICAL WHATSAPP CONTACT SELECTION ACTION REQUIRED]:\n"
                            f"You typed a contact name in WhatsApp Search. Search results appear below.\n"
                            f"Emit [TOOL:press_key:down] NOW for Step {step_num + 1} to highlight the matching contact (or [TOOL:click|<contact>]), then press Enter to open chat!\n"
                        )
                    elif "down" in str(last_step_desc).lower():
                        if session.task_poke_count >= 2:
                            log.info(f"⚡ [TASK WATCHDOG AUTOPILOT] Contact selected in WhatsApp (Poke {session.task_poke_count}). Autonomously executing press_key:enter to open chat thread!")
                            session.task_last_activity_time = time.time()
                            from core.ai.tools_runner import run_tools_background
                            asyncio.create_task(run_tools_background(["press_key:enter"], current_accumulated_text="", gemini_session=session.gemini_session))
                            return

                        whatsapp_advice_str = (
                            f"\n💡 [CRITICAL WHATSAPP ACTION REQUIRED]:\n"
                            f"Contact is highlighted in search results. Emit [TOOL:press_key:enter] NOW for Step {step_num + 1} to open the chat thread!\n"
                        )

                    # Active chat header safety check in watchdog
                    for wrong_kw in ("ankit singh (you)", "message yourself", "(you)"):
                        if wrong_kw in visible_targets_str.lower() and not any(k in (goal or "").lower() for k in ("yourself", "ankit")):
                            whatsapp_advice_str += (
                                f"\n🚨 [CRITICAL RECIPIENT CHAT HEADER SAFETY WARNING]:\n"
                                f"Active chat header on screen is '{wrong_kw.title()}'. Target recipient chat is NOT open!\n"
                                f"DO NOT type message or press enter into this chat! That will send message to {honorific} himself!\n"
                                f"You MUST search for and open the intended recipient chat first.\n"
                            )
                            break

                poke_text = (
                    f"[TASK IN-PROGRESS WATCHDOG POKE (Attempt {session.task_poke_count})]:\n"
                    f"🎯 OVERARCHING GOAL: '{goal}' is INCOMPLETE! User is waiting.\n"
                    f"📍 CURRENT TASK STAGE:\n"
                    f"- Steps Completed So Far : Step {step_num} (Last action: '{last_step_desc}')\n"
                    f"- Active Application     : '{obs.active_application}'\n"
                    f"- Active Window Title   : '{obs.current_location}'\n"
                    f"- Open Dialogs          : {obs.dialogs if obs.dialogs else 'None'}\n"
                    f"- Visible UI Elements   : {visible_targets_str}\n"
                    f"- Verification Evidence : {evidence}\n"
                    f"{search_advice_str}\n"
                    f"{whatsapp_advice_str}\n"
                    f"🚨 MANDATORY ACTION FOR NOVA:\n"
                    f"You must continue executing the task! DO NOT GO SILENT or wait for the user to speak.\n"
                    f"Look at the screen state above and emit EXACTLY ONE tool tag for Step {step_num + 1} now (e.g. [TOOL:press_key:down], [TOOL:press_key:enter], [TOOL:type:...], or [TOOL:click:...]) to progress towards '{goal}'.\n"
                    f"Do NOT say 'ho gaya' or claim completion until '{goal}' is factually confirmed on screen."
                )

            if session.gemini_session and hasattr(session.gemini_session, "send_text"):
                await session.gemini_session.send_text(poke_text)
        except Exception as ex:
            log.warning(f"Error in _poke_gemini_task_progress: {ex}")

    def start_runtime_session(self):
        """Initializes voice pipeline, connects to Gemini Live, and starts inactivity watchdog."""
        if not self._is_running or not self.loop:
            return

        from core.config import get_setup_status
        setup_check = get_setup_status(self.product_name)
        if not (setup_check.get("is_complete") and setup_check.get("is_activated")):
            log.warning(f"⛔ Cannot start runtime session for [{self.product_name}]: Not activated or setup incomplete (status={setup_check.get('activation_status')}).")
            return

        session = get_session()
        if getattr(session, "runtime_session_started", False) and session.gemini_session and hasattr(session.gemini_session, "_is_ws_open") and session.gemini_session._is_ws_open(session.gemini_session.gemini_ws):
            log.info(f"⚡ Live runtime session for [{self.product_name}] is already running. Skipping duplicate start.")
            return
        session.runtime_session_started = True

        log.info(f"🚀 Starting live voice session and neural pipeline for [{self.product_name}]...")
        self.start_voice_pipeline()
        try:
            curr_loop = asyncio.get_running_loop()
        except RuntimeError:
            curr_loop = None

        if curr_loop is self.loop:
            asyncio.create_task(self.connect_gemini())
            asyncio.create_task(self.inactivity_watchdog())
        else:
            asyncio.run_coroutine_threadsafe(self.connect_gemini(), self.loop)
            asyncio.run_coroutine_threadsafe(self.inactivity_watchdog(), self.loop)

    async def run(self):
        """Master async event loop for the orchestrator."""
        self.loop = asyncio.get_running_loop()
        session = get_session()
        session.session_loop = self.loop
        self._is_running = True

        # 1. Start WebSocket Server (always starts so UI can connect)
        await self.start_ws_server()

        # 2. Start Drain Queue Task
        asyncio.create_task(drain_emit_queue())

        # 3. WebSocket bridge is ready — auto-start session if setup is complete
        from core.config import get_setup_status
        setup_info = get_setup_status(self.product_name)
        if setup_info.get("is_activated") and setup_info.get("is_startup") and setup_info.get("is_complete"):
            log.info(f"🔐 [{self.product_name}] Setup verified — launching live Gemini session...")
            self.start_runtime_session()
        else:
            missing = setup_info.get("missing", [])
            log.info(f"🔐 [{self.product_name}] Setup/Onboarding required (Missing: {missing}). Waiting for user onboarding in UI...")

        # 4. Keep orchestrator loop alive
        while self._is_running:
            await asyncio.sleep(1.0)

    def stop(self):
        """Stops the orchestrator loop, closes voice streams, and disconnects Gemini."""
        self._is_running = False
        session = get_session()
        session.runtime_session_started = False
        session.is_connecting_gemini = False
        if getattr(session, "mic_instance", None):
            try:
                session.mic_instance.stop()
            except Exception:
                pass
        if getattr(session, "gemini_session", None):
            try:
                if hasattr(session.gemini_session, "close"):
                    session.gemini_session.close()
            except Exception:
                pass
            session.gemini_session = None
