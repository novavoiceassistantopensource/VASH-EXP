"""
core/bridge/ws_handler.py — WebSocket JSON-RPC & UI event handling, memory, and system diagnostics.
"""

import os
import sys
import json
import time
import asyncio
import logging
from datetime import datetime
from typing import Optional, Any, Dict, List
import websockets

from core.config import (
    ROOT_DIR,
    get_gemini_config,
    get_setup_status,
    save_to_windows_env,
    sync_registry_to_env,
    get_user_data_dir,
    get_product_profile_path
)
from core.security.activation import activate_key
from core.memory.memory_manager import read_memory, save_memory, append_memory_turn
from core.bridge.emitters import (
    safe_ws_send,
    safe_bridge_emit,
    async_bridge_emit,
    broadcast_audio_devices
)
from core.context.session_context import get_session
from core.logging.latency_tracker import get_latency_tracker

log = logging.getLogger("Core.Bridge.WS")

async def send_chat_history(ws: Any, product_name: str = "MJ"):
    history = read_memory(product_name)
    user_name = os.environ.get("USER_NAME", "Boss")
    assistant_name = product_name.capitalize()
    
    formatted = []
    for h in history:
        r = h.get("role", "user")
        c = h.get("content", "")
        formatted.append({
            "sender": user_name if r == "user" else assistant_name,
            "text": c,
            "role": r,
            "timestamp": h.get("timestamp", "")
        })
    payload = json.dumps({"event": "chatHistory", "args": [json.dumps(formatted)]})
    await safe_ws_send(ws, payload)

async def handle_ws_client(
    ws: Any,
    product_name: str = "MJ",
    latency_tracker: Optional[Any] = None,
    trigger_live_reconnect: Optional[Any] = None,
    start_background_fn: Optional[Any] = None
):
    """
    Main WebSocket client connection loop supporting legacy JSON array events
    and structured JSON-RPC messages from UI apps.
    """
    session = get_session()
    session.add_client(ws, is_ui=True)
    log.info(f"🌐 [WebSocket] UI Client connected for [{product_name}]: {ws.remote_address}")

    if latency_tracker is None:
        latency_tracker = get_latency_tracker()

    try:
        # Send initial state
        setup = get_setup_status(product_name)
        await safe_ws_send(ws, json.dumps({"event": "activationStatus", "args": [setup]}))
        await safe_ws_send(ws, json.dumps({"event": "micChanged", "args": [not session.mic_paused]}))
        await send_chat_history(ws, product_name)

        if setup.get("is_complete") and setup.get("is_activated"):
            if not getattr(session, "runtime_session_started", False):
                session.runtime_session_started = True
                log.info(f"⚡ [WebSocket] Client connected and setup verified. Starting live session for [{product_name}]...")
                if start_background_fn:
                    start_background_fn()
                elif trigger_live_reconnect:
                    asyncio.create_task(trigger_live_reconnect(reason="client_connected"))

        async for message in ws:
            if not message:
                continue

            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                continue

            try:
                # 1. Structured JSON-RPC Request: {"type": "request", "action": "...", "args": [...], "correlation_id": "..."}
                if isinstance(data, dict) and (data.get("type") == "request" or "action" in data):
                    action = data.get("action")
                    args = data.get("args", [])
                    cid = data.get("correlation_id", "")

                    if action == "getActivationStatus":
                        status = get_setup_status(product_name)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(status)}))

                    elif action == "activateKey":
                        key = args[0].strip() if args else ""
                        success, msg, variant = activate_key(key, env_prefix=product_name)
                        res_data = {"success": success, "message": msg, "variant": variant}
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res_data)}))

                    elif action == "saveSettings":
                        try:
                            prof_path = get_product_profile_path(product_name)
                            prof = {}
                            if prof_path.exists():
                                try:
                                    prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                except Exception:
                                    pass
                            
                            keys = ["google_api_key", "groq_api_key", "openrouter_api_key", "name", "language", "assistant_name", "access_key", "gmail_id", "gmail_app_pass"]
                            for i, k in enumerate(keys):
                                if i < len(args) and args[i] is not None:
                                    val_s = str(args[i]).strip()
                                    prof[k] = val_s
                                    save_to_windows_env(k.upper(), val_s)
                                    save_to_windows_env(f"{product_name.upper()}_{k.upper()}", val_s)

                            prof_path.parent.mkdir(parents=True, exist_ok=True)
                            prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")
                            res = {"status": "success", "message": "Settings saved successfully."}
                        except Exception as e:
                            res = {"status": "error", "message": str(e)}
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res)}))

                    elif action == "saveOnboardingProgress":
                        try:
                            status_val = args[0] if args else "completed"
                            prof_data_raw = args[1] if len(args) > 1 else "{}"
                            prof_data = json.loads(prof_data_raw) if isinstance(prof_data_raw, str) else (prof_data_raw or {})
                            
                            prof_path = get_product_profile_path(product_name)
                            prof = {}
                            if prof_path.exists():
                                try:
                                    prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                except Exception:
                                    pass

                            prof.update(prof_data)
                            prof["onboarding_status"] = status_val
                            if status_val == "completed":
                                prof["is_startup"] = "1"

                            prof_path.parent.mkdir(parents=True, exist_ok=True)
                            prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")

                            env_to_save = {
                                f"{product_name.upper()}_ONBOARDING_STATUS": status_val,
                                "ONBOARDING_STATUS": status_val,
                            }
                            if status_val == "completed":
                                env_to_save[f"{product_name.upper()}_IS_STARTUP"] = "1"
                                env_to_save["IS_STARTUP"] = "1"

                            save_to_windows_env(env_to_save)
                            res = {"status": "success", "message": "Onboarding progress saved."}
                        except Exception as e:
                            res = {"status": "error", "message": str(e)}
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res)}))

                    elif action == "saveEnvSettings":
                        try:
                            env_dict = args[0] if args and isinstance(args[0], dict) else {}
                            if isinstance(args[0], str):
                                try:
                                    env_dict = json.loads(args[0])
                                except Exception:
                                    env_dict = {}

                            if env_dict:
                                save_to_windows_env(env_dict)
                                prof_path = get_product_profile_path(product_name)
                                prof = {}
                                if prof_path.exists():
                                    try:
                                        prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                    except Exception:
                                        pass

                                field_map = {
                                    "GOOGLE_API_KEY": "google_api_key",
                                    "GROQ_API_KEY": "groq_api_key",
                                    "OPENROUTER_API_KEY": "openrouter_api_key",
                                    "USER_NAME": "name",
                                    "LAN": "language",
                                    "AGENT_NAME": "assistant_name",
                                    "ASSISTANT_NAME": "assistant_name",
                                    f"{product_name.upper()}_AGENT_NAME": "assistant_name",
                                    "ACCESS_KEY": "access_key",
                                    "GMAIL_ID": "gmail_id",
                                    "APP_PASS": "gmail_app_pass",
                                    "VOICE_NAME": "voice_name",
                                    "WAKEWORD_ENABLED": "wakeword_enabled"
                                }
                                for env_k, prof_k in field_map.items():
                                    if env_k in env_dict and env_dict[env_k] is not None:
                                        v = env_dict[env_k]
                                        prof[prof_k] = "1" if (prof_k == "wakeword_enabled" and v and v != "0") else str(v)

                                prof_path.parent.mkdir(parents=True, exist_ok=True)
                                prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")

                            res = {"status": "success", "message": "Environment settings saved."}
                        except Exception as e:
                            res = {"status": "error", "message": str(e)}
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res)}))

                    elif action == "getEnvSettings":
                        prof_path = get_product_profile_path(product_name)
                        prof = {}
                        if prof_path.exists():
                            try:
                                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                            except Exception:
                                pass

                        env_data = {
                            "USER_NAME": prof.get("name") or prof.get("user_name") or os.environ.get("USER_NAME", "Boss"),
                            "AGENT_NAME": prof.get("assistant_name") or os.environ.get("AGENT_NAME", product_name.capitalize()),
                            "LAN": prof.get("language") or os.environ.get("LAN", "Hinglish"),
                            "VOICE_NAME": prof.get("voice_name") or os.environ.get("VOICE_NAME", "Aoede"),
                            "WAKEWORD_ENABLED": str(prof.get("wakeword_enabled", os.environ.get("WAKEWORD_ENABLED", "1"))).strip() not in ("0", "false", "False"),
                            "GOOGLE_API_KEY": prof.get("google_api_key") or os.environ.get("GOOGLE_API_KEY", ""),
                            "GEMINI_MODEL": prof.get("model") or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025"),
                            "GROQ_API_KEY": prof.get("groq_api_key") or os.environ.get("GROQ_API_KEY", ""),
                            "OPENROUTER_API_KEY": prof.get("openrouter_api_key") or os.environ.get("OPENROUTER_API_KEY", ""),
                            "GMAIL_ID": prof.get("gmail_id") or os.environ.get("GMAIL_ID", ""),
                            "APP_PASS": prof.get("gmail_app_pass") or os.environ.get("APP_PASS", ""),
                            "ACCESS_KEY": prof.get("access_key") or os.environ.get(f"{product_name.upper()}_ACCESS_KEY", "") or os.environ.get("ACCESS_KEY", "")
                        }
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(env_data)}))

                    elif action == "markStartupComplete":
                        try:
                            prof_path = get_product_profile_path(product_name)
                            prof = {}
                            if prof_path.exists():
                                try:
                                    prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                except Exception:
                                    pass
                            prof["is_startup"] = "1"
                            prof["onboarding_status"] = "completed"
                            prof_path.parent.mkdir(parents=True, exist_ok=True)
                            prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")

                            save_to_windows_env({
                                f"{product_name.upper()}_IS_STARTUP": "1",
                                "IS_STARTUP": "1",
                                f"{product_name.upper()}_ONBOARDING_STATUS": "completed",
                                "ONBOARDING_STATUS": "completed"
                            })
                            res = {"status": "success", "message": "Startup marked complete."}
                        except Exception as e:
                            res = {"status": "error", "message": str(e)}
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res)}))

                    elif action == "setupUserKeys":
                        try:
                            api_key = str(args[0]).strip() if len(args) > 0 and args[0] is not None else ""
                            groq_key = str(args[1]).strip() if len(args) > 1 and args[1] is not None else ""
                            or_key = str(args[2]).strip() if len(args) > 2 and args[2] is not None else ""
                            name = str(args[3]).strip() if len(args) > 3 and args[3] is not None else ""
                            lan = str(args[4]).strip() if len(args) > 4 and args[4] is not None else ""
                            acc_key = str(args[5]).strip() if len(args) > 5 and args[5] is not None else ""
                            gmail_id = str(args[6]).strip() if len(args) > 6 and args[6] is not None else ""
                            app_pass = str(args[7]).strip() if len(args) > 7 and args[7] is not None else ""
                            profile_json = args[8] if len(args) > 8 else None

                            prof_path = get_product_profile_path(product_name)
                            prof = {}
                            if prof_path.exists():
                                try:
                                    prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                except Exception:
                                    pass

                            if profile_json:
                                try:
                                    p = json.loads(profile_json) if isinstance(profile_json, str) else profile_json
                                    if isinstance(p, dict):
                                        prof.update(p)
                                except Exception as p_err:
                                    log.warning(f"Error parsing profile_json in setupUserKeys: {p_err}")

                            if api_key:
                                prof["google_api_key"] = api_key
                            if groq_key:
                                prof["groq_api_key"] = groq_key
                            if or_key:
                                prof["openrouter_api_key"] = or_key
                            if name:
                                prof["name"] = name
                                prof["user_name"] = name
                            if lan:
                                prof["language"] = lan
                            if acc_key:
                                prof["access_key"] = acc_key
                            if gmail_id:
                                prof["gmail_id"] = gmail_id
                            if app_pass:
                                prof["gmail_app_pass"] = app_pass

                            prof["onboarding_status"] = "completed"
                            prof["is_startup"] = "1"
                            if not prof.get("assistant_name"):
                                prof["assistant_name"] = os.environ.get(f"{product_name.upper()}_AGENT_NAME", product_name.capitalize())
                            if not prof.get("voice_name"):
                                prof["voice_name"] = os.environ.get("VOICE_NAME", "Kore" if product_name.lower() == "eleven" else "Aoede")

                            prof_path.parent.mkdir(parents=True, exist_ok=True)
                            prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")

                            env_updates = {
                                "GOOGLE_API_KEY": prof.get("google_api_key", ""),
                                "USER_NAME": prof.get("name", "Boss"),
                                "LAN": prof.get("language", "Hinglish"),
                                "GROQ_API_KEY": prof.get("groq_api_key", ""),
                                "OPENROUTER_API_KEY": prof.get("openrouter_api_key", ""),
                                "GMAIL_ID": prof.get("gmail_id", ""),
                                "APP_PASS": prof.get("gmail_app_pass", ""),
                                "ONBOARDING_STATUS": "completed",
                                "IS_STARTUP": "1",
                                f"{product_name.upper()}_ONBOARDING_STATUS": "completed",
                                f"{product_name.upper()}_IS_STARTUP": "1",
                            }
                            if acc_key:
                                env_updates[f"{product_name.upper()}_ACCESS_KEY"] = acc_key
                                env_updates["ACCESS_KEY"] = acc_key
                                try:
                                    pass  # moved activate_key import to module top
                                    activate_key(acc_key, env_prefix=product_name)
                                except Exception as act_err:
                                    log.warning(f"Activation check during setupUserKeys note: {act_err}")
                                    env_updates[f"{product_name.upper()}_IS_ACTIVATED"] = "1"
                                    env_updates["IS_ACTIVATED"] = "1"

                            save_to_windows_env(env_updates)
                            log.info(f"✅ [setupUserKeys] Saved credentials and marked setup completed for [{product_name}].")

                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                            # Emit updated activationStatus
                            updated_setup = get_setup_status(product_name)
                            await safe_ws_send(ws, json.dumps({"event": "activationStatus", "args": [updated_setup]}))
                        except Exception as e:
                            log.error(f"❌ [setupUserKeys] Error: {e}", exc_info=True)
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": f"error: {str(e)}"}))

                    elif action == "getUserProfile":
                        prof_path = get_product_profile_path(product_name)
                        prof = {}
                        if prof_path.exists():
                            try:
                                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                            except Exception:
                                pass
                        if not prof.get("google_api_key"):
                            prof["google_api_key"] = os.environ.get("GOOGLE_API_KEY", "")
                        if not prof.get("name"):
                            prof["name"] = os.environ.get("USER_NAME", "Boss")
                        if not prof.get("language"):
                            prof["language"] = os.environ.get("LAN", "Hinglish")
                        if not prof.get("access_key"):
                            prof["access_key"] = os.environ.get(f"{product_name.upper()}_ACCESS_KEY", os.environ.get("ACCESS_KEY", ""))
                        if not prof.get("groq_api_key"):
                            prof["groq_api_key"] = os.environ.get("GROQ_API_KEY", "")
                        if not prof.get("openrouter_api_key"):
                            prof["openrouter_api_key"] = os.environ.get("OPENROUTER_API_KEY", "")
                        if not prof.get("gmail_id"):
                            prof["gmail_id"] = os.environ.get("GMAIL_ID", "")
                        if not prof.get("gmail_app_pass"):
                            prof["gmail_app_pass"] = os.environ.get("APP_PASS", "")
                        if not prof.get("assistant_name"):
                            prof["assistant_name"] = os.environ.get(f"{product_name.upper()}_AGENT_NAME", os.environ.get("AGENT_NAME", product_name.capitalize()))
                        if not prof.get("voice_name"):
                            prof["voice_name"] = os.environ.get("VOICE_NAME", "Kore" if product_name.lower() == "eleven" else "Aoede")

                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(prof)}))

                    elif action == "saveUserProfile":
                        try:
                            prof_data_raw = args[0] if args else "{}"
                            prof_data = json.loads(prof_data_raw) if isinstance(prof_data_raw, str) else (prof_data_raw or {})
                            prof_path = get_product_profile_path(product_name)
                            prof = {}
                            if prof_path.exists():
                                try:
                                    prof = json.loads(prof_path.read_text(encoding="utf-8"))
                                except Exception:
                                    pass
                            prof.update(prof_data)
                            prof_path.parent.mkdir(parents=True, exist_ok=True)
                            prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")
                            res = "ok"
                        except Exception as e:
                            res = f"error: {str(e)}"
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "isProfileFilled":
                        prof_path = get_product_profile_path(product_name)
                        prof = {}
                        if prof_path.exists():
                            try:
                                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                            except Exception:
                                pass
                        has_key = bool(prof.get("google_api_key") or os.environ.get("GOOGLE_API_KEY"))
                        has_name = bool(prof.get("name") or os.environ.get("USER_NAME"))
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": (has_key and has_name)}))

                    elif action == "getGeminiConfig":
                        cfg = get_gemini_config(product_name)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(cfg)}))

                    elif action == "resetOnboarding":
                        prof_path = get_product_profile_path(product_name)
                        prof = {}
                        if prof_path.exists():
                            try:
                                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                            except Exception:
                                pass
                        prof["onboarding_status"] = "pending"
                        prof["is_startup"] = "0"
                        prof["completed_steps"] = []
                        prof_path.parent.mkdir(parents=True, exist_ok=True)
                        prof_path.write_text(json.dumps(prof, indent=2), encoding="utf-8")
                        save_to_windows_env({
                            f"{product_name.upper()}_ONBOARDING_STATUS": "pending",
                            "ONBOARDING_STATUS": "pending",
                            f"{product_name.upper()}_IS_STARTUP": "0",
                            "IS_STARTUP": "0"
                        })
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action in ("ui_ready", "uiReady"):
                        session.ui_ready = True
                        log.info(f"⚡ [WebSocket] UI marked ready for [{product_name}].")
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action in ("startSession", "startMJSession", "startNovaSession", "startElevenSession"):
                        if getattr(session, "runtime_session_started", False):
                            log.info(f"⚡ [WebSocket] Received [{action}] but live session for [{product_name}] is already running. Acknowledging ok.")
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))
                            continue

                        setup_check = get_setup_status(product_name)
                        if setup_check.get("is_complete") and setup_check.get("is_activated"):
                            log.info(f"⚡ [WebSocket] Received [{action}]. Setup verified — starting runtime session...")
                            session.runtime_session_started = True
                            if start_background_fn:
                                start_background_fn()
                            elif trigger_live_reconnect:
                                asyncio.create_task(trigger_live_reconnect(reason="session_started"))
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))
                        else:
                            missing_fields = setup_check.get("missing", [])
                            log.warning(f"⚠️ [{action}] blocked — setup incomplete (Missing: {missing_fields}). Onboarding must complete first.")
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "setup_incomplete"}))

                    elif action == "reconnectGemini":
                        if trigger_live_reconnect:
                            asyncio.create_task(trigger_live_reconnect(reason="user_requested"))
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action == "executeTool":
                        tool_str = args[0] if args else ""
                        from core.ai.tools_runner import execute_tool_action_async
                        from core.tools.executor import is_silent
                        res, _ = await execute_tool_action_async(tool_str)
                        inject_text = ""
                        if not is_silent(tool_str) and res:
                            inject_text = f"[TOOL RESULT for {tool_str}]: {res}"
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": inject_text or res or "ok"}))

                    elif action == "getDailyBriefing":
                        from core.tools.registry import ToolRegistry
                        briefing = ToolRegistry.handle_tool("briefing")
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": briefing}))

                    elif action == "getHudTelemetry":
                        from core.tools.common.briefing import get_hud_telemetry_payload
                        telemetry = await asyncio.to_thread(get_hud_telemetry_payload, product_name)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(telemetry)}))
                        # Also emit event for reactive listening
                        await safe_ws_send(ws, json.dumps({"event": "hudTelemetry", "args": [json.dumps(telemetry)]}))
                        if isinstance(telemetry, dict) and telemetry.get("news"):
                            await safe_ws_send(ws, json.dumps({"event": "briefingNews", "args": [telemetry.get("news")]}))

                    elif action == "getReminders":
                        from core.tools.common.reminder import get_all_reminders
                        rems = await asyncio.to_thread(get_all_reminders)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": rems}))

                    elif action == "createReminder":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        label = payload.get("label", "Reminder")
                        time_expr = payload.get("time_expr", "30m")
                        action_cmd = payload.get("action", "")
                        from core.tools.common.reminder import add_reminder, get_all_reminders
                        await asyncio.to_thread(add_reminder, label, time_expr, action_cmd)
                        rems = await asyncio.to_thread(get_all_reminders)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": {"success": True, "reminders": rems}}))

                    elif action == "deleteReminder":
                        rem_id = args[0] if args else ""
                        from core.tools.common.reminder import delete_reminder
                        rems = await asyncio.to_thread(delete_reminder, rem_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": {"success": True, "reminders": rems}}))

                    elif action == "toggleReminder":
                        rem_id = args[0] if args else ""
                        from core.tools.common.reminder import toggle_reminder_status
                        rems = await asyncio.to_thread(toggle_reminder_status, rem_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": {"success": True, "reminders": rems}}))

                    # ── Notes RPC Actions ──
                    elif action == "getNotes":
                        from core.bridge.feature_handlers import get_notes
                        notes = await asyncio.to_thread(get_notes)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": notes}))

                    elif action == "saveNote":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        from core.bridge.feature_handlers import save_note
                        res = await asyncio.to_thread(save_note, payload)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "deleteNote":
                        note_id = args[0] if args else ""
                        from core.bridge.feature_handlers import delete_note
                        res = await asyncio.to_thread(delete_note, note_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Calendar RPC Actions ──
                    elif action == "getCalendarEvents":
                        from core.bridge.feature_handlers import get_calendar_events
                        events = await asyncio.to_thread(get_calendar_events)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": events}))

                    elif action == "createCalendarEvent":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        from core.bridge.feature_handlers import create_calendar_event
                        res = await asyncio.to_thread(create_calendar_event, payload)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "updateCalendarEvent":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        from core.bridge.feature_handlers import update_calendar_event
                        res = await asyncio.to_thread(update_calendar_event, payload)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "deleteCalendarEvent":
                        event_id = args[0] if args else ""
                        from core.bridge.feature_handlers import delete_calendar_event
                        res = await asyncio.to_thread(delete_calendar_event, event_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Memories RPC Actions ──
                    elif action == "getMemories":
                        from core.bridge.feature_handlers import get_memories
                        mems = await asyncio.to_thread(get_memories)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": mems}))

                    elif action == "addMemory":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        from core.bridge.feature_handlers import add_memory
                        res = await asyncio.to_thread(add_memory, payload)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "deleteMemory":
                        mem_id = args[0] if args else ""
                        from core.bridge.feature_handlers import delete_memory
                        res = await asyncio.to_thread(delete_memory, mem_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "clearMemories":
                        from core.bridge.feature_handlers import clear_memories
                        res = await asyncio.to_thread(clear_memories)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Apps RPC Actions ──
                    elif action == "getAvailableApps":
                        from core.bridge.feature_handlers import get_available_apps
                        apps = await asyncio.to_thread(get_available_apps)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": apps}))

                    elif action == "launchApp":
                        app_name = args[0] if args else ""
                        from core.bridge.feature_handlers import launch_app
                        res = await asyncio.to_thread(launch_app, app_name)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Automation RPC Actions ──
                    elif action == "getAutomations":
                        from core.bridge.feature_handlers import get_automations
                        autos = await asyncio.to_thread(get_automations)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": autos}))

                    elif action == "saveAutomation":
                        payload = args[0] if args and isinstance(args[0], dict) else {}
                        from core.bridge.feature_handlers import save_automation
                        res = await asyncio.to_thread(save_automation, payload)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "deleteAutomation":
                        auto_id = args[0] if args else ""
                        from core.bridge.feature_handlers import delete_automation
                        res = await asyncio.to_thread(delete_automation, auto_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "toggleAutomation":
                        auto_id = args[0] if args else ""
                        from core.bridge.feature_handlers import toggle_automation
                        res = await asyncio.to_thread(toggle_automation, auto_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "runAutomation":
                        auto_id = args[0] if args else ""
                        from core.bridge.feature_handlers import run_automation
                        res = await asyncio.to_thread(run_automation, auto_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Workflow / Macro Recording Actions ──
                    elif action == "startWorkflowRecording":
                        from core.tools.common.workflow_recorder import recorder_instance
                        res = await asyncio.to_thread(recorder_instance.start_recording)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "stopWorkflowRecording":
                        from core.tools.common.workflow_recorder import recorder_instance
                        res = await asyncio.to_thread(recorder_instance.stop_recording)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "getRecordingStatus":
                        from core.tools.common.workflow_recorder import recorder_instance
                        res = await asyncio.to_thread(recorder_instance.get_status)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Files RPC Actions ──
                    elif action == "listFiles":
                        dir_p = args[0] if args and args[0] else None
                        from core.bridge.feature_handlers import list_files
                        res = await asyncio.to_thread(list_files, dir_p)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "openFile":
                        file_p = args[0] if args and args[0] else ""
                        from core.bridge.feature_handlers import open_file
                        res = await asyncio.to_thread(open_file, file_p)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "deleteFile":
                        file_p = args[0] if args and args[0] else ""
                        from core.bridge.feature_handlers import delete_file
                        res = await asyncio.to_thread(delete_file, file_p)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    elif action == "createFile":
                        p_dir = args[0] if len(args) > 0 else ""
                        f_name = args[1] if len(args) > 1 else "untitled"
                        is_dir = bool(args[2]) if len(args) > 2 else False
                        from core.bridge.feature_handlers import create_file
                        res = await asyncio.to_thread(create_file, p_dir, f_name, is_dir)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": res}))

                    # ── Weather RPC Action ──
                    elif action == "getWeather":
                        from core.bridge.feature_handlers import get_weather
                        w = await asyncio.to_thread(get_weather)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": w}))

                    elif action == "fetchEmails":
                        count = int(args[0]) if args and str(args[0]).isdigit() else 15
                        folder = str(args[1]) if len(args) > 1 and args[1] else "INBOX"
                        from core.tools.common.email import fetch_emails
                        emails = await asyncio.to_thread(fetch_emails, count, folder)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(emails)}))

                    elif action == "readEmail":
                        uid = str(args[0]) if args else ""
                        from core.tools.common.email import read_email
                        detail = await asyncio.to_thread(read_email, uid)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(detail)}))

                    elif action == "sendEmailDirect":
                        to_email = str(args[0]) if len(args) > 0 else ""
                        subject = str(args[1]) if len(args) > 1 else ""
                        body = str(args[2]) if len(args) > 2 else ""
                        cc = str(args[3]) if len(args) > 3 and args[3] else None
                        from core.tools.common.email import send_email_direct
                        res = await asyncio.to_thread(send_email_direct, to_email, subject, body, cc)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(res)}))

                    # ── WhatsApp Companion & Automation RPC Actions ──
                    elif action == "getWhatsAppSettings":
                        from core.events.rules_manager import get_rules_manager
                        rules_mgr = get_rules_manager()
                        settings = await asyncio.to_thread(rules_mgr.get_whatsapp_settings)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(settings)}))

                    elif action == "saveWhatsAppSettings":
                        updates = args[0] if args and isinstance(args[0], dict) else {}
                        if args and isinstance(args[0], str):
                            try:
                                updates = json.loads(args[0])
                            except Exception:
                                updates = {}
                        from core.events.rules_manager import get_rules_manager
                        rules_mgr = get_rules_manager()
                        success = await asyncio.to_thread(rules_mgr.update_whatsapp_settings, updates)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": success})}))

                    elif action == "addWhatsAppContactRule":
                        contact = str(args[0]) if len(args) > 0 and args[0] is not None else ""
                        mode = str(args[1]) if len(args) > 1 and args[1] is not None else "auto_reply"
                        enabled = bool(args[2]) if len(args) > 2 and args[2] is not None else True
                        instruction = str(args[3]) if len(args) > 3 and args[3] is not None else ""
                        from core.events.rules_manager import get_rules_manager
                        rules_mgr = get_rules_manager()
                        res = await asyncio.to_thread(rules_mgr.set_chat_rule, contact, mode=mode, enabled=enabled, instruction=instruction)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": True, "message": res})}))

                    elif action == "deleteWhatsAppContactRule":
                        contact = str(args[0]) if args and args[0] is not None else ""
                        from core.events.rules_manager import get_rules_manager
                        rules_mgr = get_rules_manager()
                        res = await asyncio.to_thread(rules_mgr.delete_chat_rule, contact)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": True, "message": res})}))

                    elif action == "toggleWhatsAppContactRule":
                        contact = str(args[0]) if len(args) > 0 and args[0] is not None else ""
                        enabled = bool(args[1]) if len(args) > 1 and args[1] is not None else True
                        from core.events.rules_manager import get_rules_manager
                        rules_mgr = get_rules_manager()
                        res = await asyncio.to_thread(rules_mgr.toggle_chat_rule, contact, enabled)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": True, "message": res})}))

                    elif action == "getWhatsAppScheduledMessages":
                        from core.events.message_scheduler import get_message_scheduler
                        scheduler = get_message_scheduler()
                        tasks = await asyncio.to_thread(scheduler.list_scheduled)
                        task_dicts = [t.to_dict() if hasattr(t, "to_dict") else t for t in tasks]
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(task_dicts)}))

                    elif action == "scheduleWhatsAppMessage":
                        contact = str(args[0]) if len(args) > 0 and args[0] is not None else ""
                        time_expr = str(args[1]) if len(args) > 1 and args[1] is not None else ""
                        msg = str(args[2]) if len(args) > 2 and args[2] is not None else ""
                        is_rec = bool(args[3]) if len(args) > 3 and args[3] is not None else False
                        freq = str(args[4]) if len(args) > 4 and args[4] is not None else "none"
                        from core.events.message_scheduler import get_message_scheduler
                        scheduler = get_message_scheduler()
                        ok, detail, task = await asyncio.to_thread(scheduler.schedule_message, contact, time_expr, msg, is_rec, freq)
                        task_data = task.to_dict() if task and hasattr(task, "to_dict") else None
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": ok, "message": detail, "task": task_data})}))

                    elif action == "cancelWhatsAppScheduledMessage":
                        task_id = str(args[0]) if args and args[0] is not None else ""
                        from core.events.message_scheduler import get_message_scheduler
                        scheduler = get_message_scheduler()
                        ok, msg = await asyncio.to_thread(scheduler.cancel_scheduled, task_id)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": ok, "message": msg})}))

                    elif action == "modifyWhatsAppScheduledMessage":
                        task_id = str(args[0]) if len(args) > 0 and args[0] is not None else ""
                        new_time = str(args[1]) if len(args) > 1 and args[1] is not None else None
                        new_msg = str(args[2]) if len(args) > 2 and args[2] is not None else None
                        from core.events.message_scheduler import get_message_scheduler
                        scheduler = get_message_scheduler()
                        ok, msg = await asyncio.to_thread(scheduler.modify_scheduled, task_id, new_time, new_msg)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps({"success": ok, "message": msg})}))

                    elif action == "getAudioInputDevices":
                        from core.bridge.emitters import get_audio_devices_data
                        devices = get_audio_devices_data()["inputs"]
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(devices)}))

                    elif action == "getAudioOutputDevices":
                        from core.bridge.emitters import get_audio_devices_data
                        devices = get_audio_devices_data()["outputs"]
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(devices)}))

                    elif action == "getAudioDevices":
                        from core.bridge.emitters import get_audio_devices_data
                        devices = get_audio_devices_data()
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": json.dumps(devices)}))

                    elif action == "switchMicDevice":
                        dev_id = args[0] if args else None
                        if session.mic_instance and dev_id is not None:
                            session.mic_instance.switch_to_device(dev_id)
                            broadcast_audio_devices()
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action == "switchOutputDevice":
                        dev_id = args[0] if args else None
                        spk = session.speaker_instance or getattr(session, "speaker", None)
                        if spk and dev_id is not None:
                            spk.switch_to_device(dev_id)
                            broadcast_audio_devices()
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action in ("toggleMic", "toggleMicMute"):
                        if args and args[0] is not None:
                            val = args[0]
                            if isinstance(val, str):
                                state = val.lower() not in ("0", "false", "off", "pause", "muted")
                            else:
                                state = bool(val)
                        else:
                            state = bool(session.mic_paused)  # Toggle: if paused, new state is True (active)

                        session.mic_paused = not state
                        if session.mic_instance:
                            if state:
                                session.mic_instance.resume()
                            else:
                                session.mic_instance.pause()
                        else:
                            safe_bridge_emit("micChanged", state)
                            if not state:
                                safe_bridge_emit("micEnergy", 0.0)
                                safe_bridge_emit("mouthUpdate", 0.0)

                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": not session.mic_paused}))

                    elif action == "pauseMic":
                        session.mic_paused = True
                        if session.mic_instance:
                            session.mic_instance.pause()
                        else:
                            safe_bridge_emit("micChanged", False)
                            safe_bridge_emit("micEnergy", 0.0)
                            safe_bridge_emit("mouthUpdate", 0.0)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action == "resumeMic":
                        session.mic_paused = False
                        if session.mic_instance:
                            session.mic_instance.resume()
                        else:
                            safe_bridge_emit("micChanged", True)
                        await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))

                    elif action == "sendTextMessage":
                        raw_text = args[0] if args else ""
                        if isinstance(raw_text, dict):
                            raw_text = raw_text.get("text") or raw_text.get("content") or raw_text.get("message") or ""
                        t_clean = str(raw_text).strip() if raw_text is not None else ""
                        if t_clean:
                            if t_clean.lower() in ("stop", "cancel", "abort", "wait", "nova wait", "ruk jao", "stop.", "cancel."):
                                session.tool_cancel_flag.set()
                                log.info("🛑 [TEXT CANCEL] User text interrupt detected: setting tool_cancel_flag.")
                            ts_str = datetime.now().strftime("%I:%M %p")
                            safe_bridge_emit("transcriptUpdate", "user", t_clean, "append")
                            safe_bridge_emit("chatUpdate", json.dumps({"type": "message", "role": "user", "content": t_clean, "ts": ts_str}))
                            append_memory_turn("user", t_clean, product_name)
                            session.ui_text_queue.put(t_clean)
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "ok"}))
                        else:
                            await safe_ws_send(ws, json.dumps({"type": "response", "correlation_id": cid, "result": "empty"}))

                    elif action == "closeWindow":
                        log.info("Close request from UI. Terminating...")
                        os._exit(0)

                # 2. Legacy event dispatch: {"event": "...", "args": [...]}
                elif isinstance(data, dict) and "event" in data:
                    event = data.get("event")
                    args = data.get("args", [])

                    if event == "requestInitState":
                        status = get_setup_status(product_name)
                        await safe_ws_send(ws, json.dumps({"event": "activationStatus", "args": [status]}))
                        await safe_ws_send(ws, json.dumps({"event": "micChanged", "args": [not session.mic_paused]}))
                        broadcast_audio_devices()

                    elif event == "sendTextMessage":
                        text = args[0] if args else ""
                        if text and text.strip():
                            t_clean = text.strip()
                            if t_clean.lower() in ("stop", "cancel", "abort", "wait", "nova wait", "ruk jao", "stop.", "cancel."):
                                session.tool_cancel_flag.set()
                                log.info("🛑 [TEXT CANCEL] User text interrupt detected: setting tool_cancel_flag.")
                            ts_str = datetime.now().strftime("%I:%M %p")
                            safe_bridge_emit("transcriptUpdate", "user", t_clean, "append")
                            safe_bridge_emit("chatUpdate", json.dumps({"type": "message", "role": "user", "content": t_clean, "ts": ts_str}))
                            pass  # removed duplicate local import (already imported at top)
                            append_memory_turn("user", t_clean, product_name)
                            session.ui_text_queue.put(t_clean)

                    elif event in ("toggleMic", "toggleMicMute"):
                        if args and args[0] is not None:
                            val = args[0]
                            if isinstance(val, str):
                                state = val.lower() not in ("0", "false", "off", "pause", "muted")
                            else:
                                state = bool(val)
                        else:
                            state = bool(session.mic_paused)

                        session.mic_paused = not state
                        if session.mic_instance:
                            if state:
                                session.mic_instance.resume()
                            else:
                                session.mic_instance.pause()
                        else:
                            safe_bridge_emit("micChanged", state)
                            if not state:
                                safe_bridge_emit("micEnergy", 0.0)
                                safe_bridge_emit("mouthUpdate", 0.0)

                    elif event == "pauseMic":
                        session.mic_paused = True
                        if session.mic_instance:
                            session.mic_instance.pause()
                        else:
                            safe_bridge_emit("micChanged", False)
                            safe_bridge_emit("micEnergy", 0.0)
                            safe_bridge_emit("mouthUpdate", 0.0)

                    elif event == "resumeMic":
                        session.mic_paused = False
                        if session.mic_instance:
                            session.mic_instance.resume()
                        else:
                            safe_bridge_emit("micChanged", True)

                    elif event == "switchMicDevice":
                        dev_id = args[0] if args else None
                        if session.mic_instance and dev_id is not None:
                            session.mic_instance.switch_to_device(dev_id)
                            broadcast_audio_devices()

                    elif event == "switchOutputDevice":
                        dev_id = args[0] if args else None
                        spk = session.speaker_instance or getattr(session, "speaker", None)
                        if spk and dev_id is not None:
                            spk.switch_to_device(dev_id)
                            broadcast_audio_devices()

                    elif event in ("getAudioInputDevices", "getAudioOutputDevices", "getAudioDevices"):
                        broadcast_audio_devices()

                    elif event == "getLatencyReport":
                        report_val = latency_tracker.report() if latency_tracker else "No latency tracker."
                        await safe_ws_send(ws, json.dumps({"event": "latencyReport", "args": [report_val]}))

                    elif event == "fetchEmails":
                        count = int(args[0]) if args and str(args[0]).isdigit() else 15
                        folder = str(args[1]) if len(args) > 1 and args[1] else "INBOX"
                        from core.tools.common.email import fetch_emails
                        emails = await asyncio.to_thread(fetch_emails, count, folder)
                        await safe_ws_send(ws, json.dumps({"event": "emailsList", "args": [emails]}))

                    elif event == "readEmail":
                        uid = str(args[0]) if args else ""
                        from core.tools.common.email import read_email
                        detail = await asyncio.to_thread(read_email, uid)
                        await safe_ws_send(ws, json.dumps({"event": "emailDetail", "args": [detail]}))

                    elif event == "sendEmailDirect":
                        to_email = str(args[0]) if len(args) > 0 else ""
                        subject = str(args[1]) if len(args) > 1 else ""
                        body = str(args[2]) if len(args) > 2 else ""
                        cc = str(args[3]) if len(args) > 3 and args[3] else None
                        from core.tools.common.email import send_email_direct
                        res = await asyncio.to_thread(send_email_direct, to_email, subject, body, cc)
                        await safe_ws_send(ws, json.dumps({"event": "emailSendResult", "args": [res]}))

                    elif event == "closeWindow":
                        log.info("Close request from UI. Terminating...")
                        os._exit(0)

                # 3. Direct dictionary format (e.g., Nova UI custom actions)
                elif isinstance(data, dict) and "type" in data:
                    dtype = data.get("type")
                    if dtype in ("fetch_emails", "fetchEmails"):
                        count = int(data.get("count", 15))
                        folder = data.get("folder", "INBOX")
                        from core.tools.common.email import fetch_emails
                        emails = await asyncio.to_thread(fetch_emails, count, folder)
                        await safe_ws_send(ws, json.dumps({"event": "emailsList", "args": [emails], "data": emails}))

                    elif dtype in ("read_email", "readEmail"):
                        uid = str(data.get("uid", ""))
                        from core.tools.common.email import read_email
                        detail = await asyncio.to_thread(read_email, uid)
                        await safe_ws_send(ws, json.dumps({"event": "emailDetail", "args": [detail], "data": detail}))

                    elif dtype in ("send_email", "sendEmailDirect"):
                        to_email = data.get("to", "")
                        subject = data.get("subject", "")
                        body = data.get("body", "")
                        cc = data.get("cc")
                        from core.tools.common.email import send_email_direct
                        res = await asyncio.to_thread(send_email_direct, to_email, subject, body, cc)
                        await safe_ws_send(ws, json.dumps({"event": "emailSendResult", "args": [res], "data": res}))

            except Exception as ex:
                log.warning(f"Error handling message: {ex}")

    finally:
        session.remove_client(ws)
        log.info("🌐 [WebSocket] Client disconnected.")
