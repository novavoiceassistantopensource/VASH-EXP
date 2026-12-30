'''
╔══════════════════════════════════════════════════════╗
║   MJ — Windows Voice Assistant  v4                  ║
║   Echo cancel: Speaker-state AEC (queue-aware)      ║
║   Tools: modular Tools/ folder                      ║
╚══════════════════════════════════════════════════════╝
  pip install websockets sounddevice numpy
  python mj_assistant.py
'''

import socket
_orig_getaddrinfo = socket.getaddrinfo

def _custom_getaddrinfo(*args, **kwargs):
    responses = _orig_getaddrinfo(*args, **kwargs)
    ipv4_responses = [r for r in responses if r[0] == socket.AF_INET]
    if ipv4_responses:
        return ipv4_responses
    return responses

socket.getaddrinfo = _custom_getaddrinfo
import asyncio
import base64
import json
import logging
import pathlib
import queue
import threading
import time
from datetime import datetime
import os
import sys
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
_this_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_this_dir)
if _parent_dir in sys.path:
    sys.path.remove(_parent_dir)
sys.path.insert(0, _parent_dir)
if _this_dir in sys.path:
    sys.path.remove(_this_dir)
sys.path.insert(0, _this_dir)
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass
import numpy as np
import sounddevice as sd
import websockets
from scipy.signal import butter, lfilter

def _load_dotenv():
    env_path = pathlib.Path(__file__).parent.parent / '.env'
    if env_path.exists():
        try:
            for line in env_path.read_text(encoding='utf-8').splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith('#'):
                    continue
                if '=' in line:
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if not key:
                        continue
                    if not val:
                        continue
                    if os.getenv(key):
                        continue
                    os.environ[key] = val
            return
        except Exception:
            pass

_load_dotenv()
from prompt_nova_custom import (SYSTEM_PROMPT, GREETING_TRIGGER, BYE_PHRASES, EXACT_BYE)
from Tools import (handle_tool, is_silent, extract_tool, extract_all_tools)

class SessionState:
    session_loop = None
    ws_server_started = False
    session_started = False
    pending_text = ''
    ws_port = None
    mic_instance = None
    tool_executing = False
    speaker_instance = None
    drain_task_started = False

ui_text_queue = queue.Queue()
connected_clients = set()
current_session_history = []
MEMORY_LIMIT = 100
mic_paused = False
_tool_cancel_flag = threading.Event()

class IVEState:
    SLEEPING = 'Sleeping'
    WARM = 'Warm'
    ACTIVE = 'Active'
    IDLE = 'Idle'
    RECOVERING = 'Recovering'
    RECONNECTING = 'Reconnecting'
    SHUTDOWN = 'Shutdown'
    INTERRUPTED = 'Interrupted'

_ive_state = IVEState.SLEEPING
_thread_heartbeats = {}

class BoundedTimeQueue:
    '''Bounded queue with TTL aging (drop-oldest on overload).'''

    def __init__(self, maxsize: int, ttl_seconds: float):
        self.maxsize = maxsize
        self.ttl = ttl_seconds
        self.queue = queue.Queue(maxsize=maxsize)
        self.lock = threading.Lock()

    def put(self, item):
        with self.lock:
            if self.queue.full():
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    pass
            self.queue.put((item, time.time()))

    def get(self, timeout=0.05):
        while True:
            item_data, timestamp = self.queue.get(timeout=timeout)
            if time.time() - timestamp < self.ttl:
                return item_data
            log.warning(f'⏱️ IVE-Queue: Discarded stale audio chunk in Speaker (Age: {time.time() - timestamp:.2f}s)')

    def empty(self):
        return self.queue.empty()

    def qsize(self):
        return self.queue.qsize()

    def flush(self):
        with self.lock:
            while not self.queue.empty():
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    pass


class AsyncBoundedTimeQueue:
    '''Async-compatible Bounded queue with TTL aging (drop-oldest on overload).'''

    def __init__(self, maxsize: int, ttl_seconds: float):
        self.maxsize = maxsize
        self.ttl = ttl_seconds
        self.queue = asyncio.Queue(maxsize=maxsize)

    def put_nowait(self, item):
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait((item, time.time()))

    async def put(self, item):
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[1], float):
            await self.queue.put(item)
            return
        await self.queue.put((item, time.time()))

    async def get(self):
        item_data, timestamp = await self.queue.get()
        if time.time() - timestamp < self.ttl:
            return item_data
        log.warning(f'⏱️ IVE-Queue: Discarded stale audio chunk in Mic (Age: {time.time() - timestamp:.2f}s)')

    def get_nowait(self):
        while True:
            item_data, timestamp = self.queue.get_nowait()
            if time.time() - timestamp < self.ttl:
                return item_data

    def empty(self):
        return self.queue.empty()

    def qsize(self):
        return self.queue.qsize()

    def full(self):
        return self.queue.full()

    def clear(self):
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass


def _design_butterworth_bandpass(lowcut: float, highcut: float, fs: float, order: int=4):
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    b, a = butter(order, [low, high], btype='band')
    return b, a

_butter_b, _butter_a = _design_butterworth_bandpass(120.0, 7500.0, 16000)

def apply_butterworth_filter(samples: np.ndarray) -> np.ndarray:
    if len(samples) == 0:
        return samples
    try:
        y = lfilter(_butter_b, _butter_a, samples.astype(np.float32))
        return y.astype(np.int16)
    except Exception as e:
        log.error(f'Failed to apply Butterworth bandpass: {e}')
        return samples

def bandpass_filter(audio_np: np.ndarray, lowcut: float=120.0, highcut: float=7500.0, fs: float=16000.0, order: int=4) -> np.ndarray:
    if len(audio_np) == 0:
        return audio_np
    try:
        nyq = 0.5 * fs
        low = lowcut / nyq
        high = highcut / nyq
        b, a = butter(order, [low, high], btype='band')
        y = lfilter(b, a, audio_np)
        return y.astype(np.float32)
    except Exception as e:
        return audio_np

def estimate_dynamic_threshold(audio_np: np.ndarray, rate: int=16000) -> float:
    frame_size = int(rate * 0.02)
    rms_values = []
    for i in range(0, len(audio_np), frame_size):
        frame = audio_np[i:i + frame_size]
        if len(frame) < frame_size:
            break
        rms = np.sqrt(np.mean(frame.astype(np.float32) ** 2))
        rms_values.append(rms)
    if not rms_values:
        return 0.008
    rms_values.sort()
    n_noise_frames = max(1, len(rms_values) // 5)
    noise_floor = float(np.mean(rms_values[:n_noise_frames]))
    return float(np.clip(noise_floor * 2.5, 0.004, 0.04))

_emit_queue = queue.Queue(maxsize=0)
ws_locks = {}

async def safe_ws_send(ws, data):
    if ws not in ws_locks:
        ws_locks[ws] = asyncio.Lock()
    async with ws_locks[ws]:
        pass
    try:
        await ws.send(data)
    except Exception:
        pass

async def drain_emit_queue():
    try:
        batch = []
        while len(batch) < 32:
            pass
        try:
            msg = _emit_queue.get_nowait()
            batch.append(msg)
        except queue.Empty:
            pass
        else:
            if len(batch) < 32:
                pass
            if batch and connected_clients:
                for msg in batch:
                    for ws in list(connected_clients):
                        pass
    except Exception:
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.01)

def safe_bridge_emit(signal_name, *args):
    if not connected_clients:
        return
    msg = json.dumps({'event': signal_name, 'args': args})
    _emit_queue.put(msg)

def broadcast_audio_devices():
    try:
        all_devices = sd.query_devices()
        apis = sd.query_hostapis()
        active_name = ''
        preferred_id = None
        if SessionState.mic_instance:
            active_name = getattr(SessionState.mic_instance, '_active_device_name', '')
            preferred_id = getattr(SessionState.mic_instance, '_preferred_device_id', None)
        default_idx = sd.default.device[0]
        devices = []
        for idx, dev in enumerate(all_devices):
            if dev.get('max_input_channels', 0) > 0:
                api_idx = dev.get('hostapi', 0)
                if 'wdm-ks' in apis[api_idx].get('name', '').lower():
                    continue
                is_active = idx == preferred_id if preferred_id is not None else dev.get('name') == active_name if active_name else idx == default_idx
                devices.append({'id': idx, 'name': dev.get('name'), 'api': apis[api_idx].get('name'), 'is_active': is_active})
        safe_bridge_emit('audioInputDevices', devices)
        return
    except Exception as e:
        log.error(f'Error broadcasting audio devices: {e}')

async def async_bridge_emit(signal_name, *args):
    safe_bridge_emit(signal_name, *args)

async def send_chat_history(ws):
    try:
        await safe_ws_send(ws, json.dumps({'event': 'chatUpdate', 'args': [json.dumps({'type': 'clear'})]}))
        for entry in current_session_history:
            role = entry.get('role', '')
            content = entry.get('content', '')
            ts_raw = entry.get('timestamp', '')
        try:
            ts = datetime.fromisoformat(ts_raw).strftime('%H:%M')
        except Exception:
            ts = ''
    except Exception as e:
        log.warning(f'Error sending chat history: {e}')

async def ws_handler(ws, path=None):
    global API_KEY, WS_URL
    connected_clients.add(ws)
    log.info(f'🟢 UI connected via WebSocket: {ws.remote_address}')
    try:
        import ui_nova as ui
        status_msg = ui.check_activation_status_message()
        await safe_ws_send(ws, json.dumps({'event': 'activationStatus', 'args': [status_msg]}))
        if status_msg.get('status') == 'activated':
            await send_chat_history(ws)
    except Exception as ex:
        log.warning(f'Error sending init activation status: {ex}')
    try:
        from Tools.briefing import get_hud_telemetry_payload
        init_telemetry = get_hud_telemetry_payload('NOVA')
        await safe_ws_send(ws, json.dumps({'event': 'hudTelemetry', 'args': [json.dumps(init_telemetry)]}))
        if isinstance(init_telemetry, dict) and init_telemetry.get('news'):
            await safe_ws_send(ws, json.dumps({'event': 'briefingNews', 'args': [init_telemetry.get('news')]}))
    except Exception as _ex:
        pass
    try:
        pass
    except websockets.exceptions.ConnectionClosed:
        pass
    async for _ in ws:
        try:
            msg_str = ws
        except websockets.exceptions.ConnectionClosed:
            break
        try:
            data = json.loads(msg_str)
            action = data.get('action')
            cid = data.get('correlation_id')
            if action:
                args = data.get('args', [])
                if action == 'getUserProfile':
                    p_prof = {}
                    profile_path = pathlib.Path(_this_dir) / 'teacher_profile.json'
                    if profile_path.exists():
                        p_prof = json.loads(profile_path.read_text(encoding='utf-8'))
                    for k, env_k in (('google_api_key', 'GOOGLE_API_KEY'), ('groq_api_key', 'GROQ_API_KEY'), ('openrouter_api_key', 'OPENROUTER_API_KEY'), ('name', 'USER_NAME'), ('language', 'LAN'), ('gmail_id', 'GMAIL_ID'), ('gmail_app_pass', 'APP_PASS')):
                        if os.getenv(env_k):
                            p_prof[k] = os.getenv(env_k)
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(p_prof)}))
                elif action == 'isProfileFilled':
                    profile_path = pathlib.Path(_this_dir) / 'teacher_profile.json'
                    api_key = os.getenv('GOOGLE_API_KEY')
                    user_name = os.getenv('USER_NAME')
                    if (api_key and user_name) and profile_path.exists():
                        pass
                    filled = bool(api_key and user_name)
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': filled}))
                elif action == 'getGeminiConfig':
                    cfg = get_gemini_config()
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(cfg)}))
                elif action == 'executeTool':
                    res = await execute_tool_action_async(args[0])
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': res}))
                elif action == 'saveMemoryLog':
                    save_memory_log(args[0], args[1])
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                elif action == 'getDailyBriefing':
                    briefing = get_daily_briefing()
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': briefing}))
                elif action in ('ui_ready', 'uiReady'):
                    SessionState.ui_ready = True
                    log.info('⚡ UI marked ready.')
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                elif action in ('startSession', 'startNovaSession', 'startMJSession', 'startElevenSession'):
                    from core.config import get_setup_status
                    setup_check = get_setup_status('nova')
                    if setup_check.get('is_complete') and setup_check.get('is_activated'):
                        if not SessionState.session_started:
                            start_background()
                        await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                    else:
                        missing_fields = setup_check.get('missing', [])
                        log.warning(f'⚠️ [{action}] blocked — setup incomplete or license unverified (status: {setup_check.get('activation_status')}, missing: {missing_fields}).')
                        await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'setup_incomplete'}))
                elif action == 'markStartupComplete':
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                elif action == 'getHudTelemetry':
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(telemetry)}))
                    await safe_ws_send(ws, json.dumps({'event': 'hudTelemetry', 'args': [json.dumps(telemetry)]}))
                    if isinstance(telemetry, dict) and telemetry.get('news'):
                        await safe_ws_send(ws, json.dumps({'event': 'briefingNews', 'args': [telemetry.get('news')]}))
                elif action == 'getAudioInputDevices':
                    devices = []
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(devices)}))
                elif action == 'getAudioOutputDevices':
                    devices = []
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(devices)}))
                elif action == 'getAudioDevices':
                    devices = {'inputs': [], 'outputs': []}
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(devices)}))
                elif action == 'switchOutputDevice':
                    if hasattr(SessionState, 'speaker') and SessionState.speaker and args:
                        SessionState.speaker.switch_to_device(args[0])
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                elif action == 'switchMicDevice':
                    if SessionState.mic_instance and args:
                        SessionState.mic_instance.switch_to_device(args[0])
                        broadcast_audio_devices()
                elif action == 'toggleMic':
                    state = args[0] if args else True
                    mic_paused = not state
                    if SessionState.mic_instance:
                        if mic_paused:
                            SessionState.mic_instance.clear_queue()
                        else:
                            SessionState.mic_instance.resume()
                    await async_bridge_emit('micChanged', state)
                elif action == 'sendTextMessage':
                    text = args[0] if args else ''
                    if text.strip():
                        ui_text_queue.put(text)
                elif action == 'closeWindow':
                    log.info('Close request from UI. Terminating...')
                    os._exit(0)
                elif action == 'getActivationStatus':
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(status)}))
                elif action == 'activateKey':
                    key = args[0].strip() if args else ''
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': json.dumps(res_data)}))
                elif action == 'setupUserKeys':
                    api_key, groq_key, or_key, name, lan, acc_key, gmail_id, app_pass, profile_json = (args + [''] * 9)[:9]
                    env_updates = {'GOOGLE_API_KEY': api_key, 'USER_NAME': name, 'LAN': lan, 'NOVA_AGENT_NAME': (json.loads(profile_json).get('assistant_name') if profile_json else 'NOVA') or 'NOVA', 'GROQ_API_KEY': groq_key, 'OPENROUTER_API_KEY': or_key, 'GMAIL_ID': gmail_id, 'APP_PASS': app_pass}
                    for k, v in env_updates.items():
                        if v:
                            os.environ[k] = str(v)
                            try:
                                import ui_nova as ui
                                ui.set_env_variable(k, str(v))
                            except Exception:
                                continue
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'ok'}))
                elif action == 'startMJSession':
                    if not SessionState.session_started:
                        SessionState.session_started = True
                        log.info('🚀 Starting Nova session background thread from UI signal...')
                        start_background()
                    else:
                        log.info('⚠️ Session already running — ignoring duplicate startMJSession')
                elif action == 'reconnectGemini':
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': 'reconnect_queued'}))
                elif action == 'saveUserProfile':
                    profile_js = args[0]
                    await safe_ws_send(ws, json.dumps({'type': 'response', 'correlation_id': cid, 'result': result}))
                elif action == 'interruptSpeaker':
                    if SessionState.speaker_instance:
                        SessionState.speaker_instance.clear()
                    await async_bridge_emit('transcriptUpdate', '', '', 'finalize')
                elif action == 'logBrowserConsole':
                    pass
            else:
                event = data.get('event')
                args = data.get('args', [])
                if event == 'requestInitState':
                    import ui_nova as ui
                    status_msg = ui.check_activation_status_message()
                    await safe_ws_send(ws, json.dumps({'event': 'activationStatus', 'args': [status_msg]}))
                    await safe_ws_send(ws, json.dumps({'event': 'micChanged', 'args': [not mic_paused]}))
                elif event == 'sendTextMessage':
                    text = args[0] if args else ''
                    if text.strip():
                        ui_text_queue.put(text)
                elif event == 'toggleMic':
                    state = args[0] if args else True
                    if SessionState.mic_instance:
                        if state:
                            SessionState.mic_instance.resume()
                        else:
                            SessionState.mic_instance.pause()
                elif event == 'setMode':
                    mode = args[0] if args else 'Turbo'
                    log.info(f'UI changed mode to {mode}')
                elif event == 'fetchEmails':
                    count = int(args[0]) if args else 10
                elif event == 'readEmail':
                    uid = args[0] if args else ''
                    try:
                        from Tools import email
                        email_detail = email.read_email(uid)
                        await safe_ws_send(ws, json.dumps({'event': 'emailDetail', 'args': [email_detail]}))
                    except Exception as e:
                        log.error(f'readEmail action error: {e}')
                        await safe_ws_send(ws, json.dumps({'event': 'emailDetail', 'args': [{'body': f'Error: {e}'}]}))
                    else:
                        if event == 'sendEmailDirect':
                            to_email = args[0] if len(args) > 0 else ''
                            subject = args[1] if len(args) > 1 else ''
                            message = args[2] if len(args) > 2 else ''
                            try:
                                from Tools import email
                                res = email.run(f'send|{to_email}|{subject}|{message}')
                                await safe_ws_send(ws, json.dumps({'event': 'emailSendResult', 'args': [{'status': 'ok', 'message': res}]}))
                            except Exception as e:
                                log.error(f'sendEmailDirect action error: {e}')
                                await safe_ws_send(ws, json.dumps({'event': 'emailSendResult', 'args': [{'status': 'error', 'message': str(e)}]}))
                            else:
                                if event == 'activateKey':
                                    key = args[0] if args else ''
                                    import ui_nova as ui
                                    success, res_msg = ui.web_activate_key(key)
                                    if success:
                                        status_msg = ui.check_activation_status_message()
                                    else:
                                        await safe_ws_send(ws, json.dumps({'event': 'activationStatus', 'args': [{'status': 'failed', 'message': res_msg}]}))
                                elif event == 'setupUser':
                                    api_key, user_name, lan, agent_name = args if len(args) == 4 else ('', '', '', '')
                                    import ui_nova as ui
                                    success, res_msg = ui.web_setup_user(api_key, user_name, lan, agent_name)
                                    if success:
                                        API_KEY = api_key
                                        WS_URL = f'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={API_KEY}'
                                        status_msg = ui.check_activation_status_message()
                                        await safe_ws_send(ws, json.dumps({'event': 'activationStatus', 'args': [status_msg]}))
                                        if status_msg.get('status') == 'activated':
                                            start_background()
                                    else:
                                        await safe_ws_send(ws, json.dumps({'event': 'activationStatus', 'args': [{'status': 'setup_failed', 'message': res_msg}]}))
                                else:
                                    if event == 'getAudioInputDevices':
                                        devices = []
                                    elif event == 'switchMicDevice':
                                        device_id = int(args[0]) if args else -1
                                        if SessionState.mic_instance and device_id != -1:
                                            SessionState.mic_instance.switch_to_device(device_id)
                                    elif event == 'minimizeWindow':
                                        pass
                                    elif event == 'maximizeWindow':
                                        pass
                                    elif event == 'closeWindow':
                                        log.info('Close request from Web UI. Terminating...')
                                        os._exit(0)
                                    try:
                                        if event == 'switchMicDevice':
                                            device_id = int(args[0]) if args else -1
                                            if SessionState.mic_instance and device_id != -1:
                                                SessionState.mic_instance.switch_to_device(device_id)
                                        try:
                                            import sounddevice as sd
                                            all_devices = sd.query_devices()
                                            apis = sd.query_hostapis()
                                            active_name = getattr(SessionState.mic_instance, '_active_device_name', '')
                                            preferred_id = getattr(SessionState.mic_instance, '_preferred_device_id', None)
                                            default_idx = sd.default.device[0]
                                            devices = []
                                            for idx, dev in enumerate(all_devices):
                                                if dev.get('max_input_channels', 0) > 0:
                                                    api_idx = dev.get('hostapi', 0)
                                                    if 'wdm-ks' in apis[api_idx].get('name', '').lower():
                                                        continue
                                                    is_active = idx == preferred_id if preferred_id is not None else dev.get('name') == active_name if active_name else idx == default_idx
                                                    devices.append({'id': idx, 'name': dev.get('name'), 'api': apis[api_idx].get('name'), 'is_active': is_active})
                                            await async_bridge_emit('audioInputDevices', devices)
                                        except Exception as e:
                                            log.error(f'Error broadcasting inputs after switch: {e}')
                                        else:
                                            if event == 'minimizeWindow':
                                                pass
                                            elif event == 'maximizeWindow':
                                                pass
                                            elif event == 'closeWindow':
                                                log.info('Close request from Web UI. Terminating...')
                                                os._exit(0)
                                    except Exception as ex:
                                        log.warning(f'Error processing WS message: {ex}')
        except Exception as ex:
            log.warning(f'Error processing WS message: {ex}')
            continue
    try:
        pass
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        if ws in connected_clients:
            connected_clients.remove(ws)
        log.info(f'🔴 UI disconnected: {ws.remote_address}')
        if not connected_clients:
            def check_and_exit():
                time.sleep(0.5)


current_session_history = []

def save_memory_log(role, text):
    try:
        ts = datetime.now().isoformat()
        current_session_history.append({'role': role, 'content': text.strip(), 'timestamp': ts})
        history = safe_read_memory('memory.json')
        history.append({'role': role, 'content': text.strip(), 'timestamp': ts})
        if len(history) > MEMORY_LIMIT:
            history = history[-MEMORY_LIMIT:]
        safe_save_memory_list(history, 'memory.json')
        return
    except Exception as e:
        log.warning(f'Memory save failed: {e}')

_prefetched_briefing = None
_briefing_fetch_lock = threading.Lock()
_briefing_fetching = False

def prefetch_briefing_worker():
    global _briefing_fetching, _prefetched_briefing
    with _briefing_fetch_lock:
        if _briefing_fetching:
            return
        _briefing_fetching = True
    try:
        from Tools import briefing
        log.info('⏳ Prefetching daily briefing in background...')
        res = briefing.run('briefing')
        _prefetched_briefing = res, time.time()
        log.info('✅ Daily briefing prefetched successfully.')
    except Exception as e:
        log.warning(f'Error prefetching briefing: {e}')
    try:
        try:
            from Tools.briefing import get_hud_telemetry_payload
            t_data = get_hud_telemetry_payload('NOVA')
            safe_bridge_emit('hudTelemetry', json.dumps(t_data))
            if isinstance(t_data, dict) and t_data.get('news'):
                safe_bridge_emit('briefingNews', t_data.get('news'))
        except Exception as te:
            log.debug(f'Telemetry broadcast note: {te}')
    except Exception as e:
        log.warning(f'Error prefetching briefing: {e}')
    finally:
        with _briefing_fetch_lock:
            _briefing_fetching = False
        if not None:
            pass
    with _briefing_fetch_lock:
        _briefing_fetching = False

def get_daily_briefing() -> str:
    if _prefetched_briefing:
        res, ts = _prefetched_briefing
        if time.time() - ts < 900:
            log.info('🚀 Returning cached daily briefing instantly.')
            try:
                from Tools.briefing import get_hud_telemetry_payload
                t_data = get_hud_telemetry_payload('NOVA')
                safe_bridge_emit('hudTelemetry', json.dumps(t_data))
                if isinstance(t_data, dict) and t_data.get('news'):
                    safe_bridge_emit('briefingNews', t_data.get('news'))
            except Exception:
                pass
            return res
    start_wait = time.time()
    while _briefing_fetching and time.time() - start_wait < 1.5:
        time.sleep(0.1)
    if _prefetched_briefing:
        res, ts = _prefetched_briefing
        if time.time() - ts < 1800:
            log.info('🚀 Returning prefetched daily briefing after brief wait.')
            try:
                from Tools.briefing import get_hud_telemetry_payload
                t_data = get_hud_telemetry_payload('NOVA')
                safe_bridge_emit('hudTelemetry', json.dumps(t_data))
                if isinstance(t_data, dict) and t_data.get('news'):
                    safe_bridge_emit('briefingNews', t_data.get('news'))
            except Exception:
                pass
            return res
    log.warning('Briefing not prefetched in time. Generating quick greeting fallback...')
    try:
        from Tools.briefing import get_time_of_day_quick_greeting
        chosen_greeting = get_time_of_day_quick_greeting()
    except Exception:
        return 'Swagat hai Boss! Main aapke liye bilkul ready hoon.'
    return f"[SYSTEM] Quick Greeting Report:\nGreeting: {chosen_greeting}\n\nInstruction: Give a very warm, respectful, and concise welcome back greeting to the Boss in Hinglish. Address them with 'Aap' and 'Ji Boss'. Keep it to 1-2 lines maximum and ask respectfully what they would like to do next."

def get_gemini_config() -> dict:
    try:
        import importlib
        import prompt_nova_custom
        importlib.reload(prompt_nova_custom)
        google_key = os.getenv('GOOGLE_API_KEY', '').strip()
        if not google_key:
            profile_path = pathlib.Path(_this_dir) / 'teacher_profile.json'
            if profile_path.exists():
                pass
        try:
            p_t = json.loads(profile_path.read_text(encoding='utf-8'))
            google_key = p_t.get('google_api_key', '').strip()
        except:
            pass
        else:
            now = datetime.now()
            is_dst = time.daylight and time.localtime().tm_isdst > 0
            offset_seconds = -time.altzone if is_dst else -time.timezone
            tz_offset = f'UTC{'+' if offset_seconds >= 0 else '-'}{abs(offset_seconds) // 3600:02d}:{abs(offset_seconds) % 3600 // 60:02d}'
            tz_name = time.tzname[1] if is_dst else time.tzname[0]
            time_context = f'\n\n[SYSTEM TIME CONTEXT]\n- Local Time: {now.strftime('%I:%M %p')} ({now.strftime('%H:%M:%S')})\n- Local Date: {now.strftime('%A, %B %d, %Y')}\n- Timezone: {tz_name} ({tz_offset})\nAlways use this local time as ground truth.'
            plan_instruction = ''
            agent_name = os.getenv('AGENT_NAME', 'NOVA').strip().upper()
            variant = os.getenv(f'{agent_name}_VARIANT') or os.getenv('VARIANT') or 'elite'
            var_lower = variant.lower().strip()
            if var_lower == 'base':
                plan_instruction = '\n\n[PLAN RESTRICTION - BASIC TIER]\nYou are on the BASIC plan. You ONLY have access to these core tools: System Control (Volume, Brightness, Power), Screen Clicker (click), and Daily Briefing (briefing). All other tools (like WhatsApp, Email, Spotify, Screen Text Solver, Vault, AI Code/Website Builder, PDF/Excel tools, etc.) are LOCKED and unavailable. Do NOT attempt to use any other tools. If Boss asks for a locked feature, politely inform them that they are on the Basic plan and need to upgrade to Standard or Advanced to use it.'
            elif var_lower == 'premium':
                plan_instruction = '\n\n[PLAN RESTRICTION - STANDARD TIER]\nYou are on the STANDARD plan. You have access to: System Control, Screen Clicker, Daily Briefing, WhatsApp, Email, Spotify, Notepad Document Writer, Screen Text Reader, Process Monitor, and Task Scheduler. All Advanced tools (like Vault, Live 2D Avatar, AI Code/Website Builder, Research Report Generator, Web Scraper, AI Image Generator, Excel/PDF tools, etc.) are LOCKED and unavailable. Do NOT attempt to use any locked tools. If Boss asks for a locked feature, politely inform them that they are on the Standard plan and need to upgrade to Advanced to unlock it.'
            else:
                plan_instruction = '\n\n[PLAN STATUS - ADVANCED TIER]\nYou are on the ADVANCED plan. You have access to ALL features, including Live 2D Avatar, Vault, AI Code/Website Builder, Research Report Generator, Web Scraper, AI Image Generator, Excel/PDF tools, etc.'
            system_prompt = prompt_nova_custom.SYSTEM_PROMPT + time_context + plan_instruction
            history = safe_read_memory('memory.json')
            if history:
                recent_history = history[-10:]
                history_str = ''
                for entry in recent_history:
                    role_label = 'Boss' if entry.get('role') == 'user' else agent_name
                    history_str += f'{role_label}: {entry.get('content')}\n'
                if history_str.strip():
                    system_prompt += f'\n\n━━ PREVIOUS CONVERSATION HISTORY (READ ONLY — NEVER REPEAT OR RESPOND TO THIS) ━━\n{history_str}\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
            user_lan = os.getenv('LAN', 'Hinglish').strip()
            lang_code = 'hi-IN'
            if 'sanskrit' in user_lan.lower():
                lang_code = 'sa-IN'
            elif 'english' in user_lan.lower():
                lang_code = 'en-US'
            model_name = os.getenv('GEMINI_MODEL', '').strip() or 'gemini-2.5-flash-native-audio-preview-12-2025'
    except Exception as e:
        log.error(f'Error in get_gemini_config: {e}')
        return {}
    return {'google_api_key': google_key, 'model': model_name, 'language_code': lang_code, 'system_instruction': system_prompt, 'user_name': os.getenv('USER_NAME', 'Boss').strip(), 'assistant_name': os.getenv('AGENT_NAME', 'NOVA').strip(), 'voice_name': 'Charon', 'workspace': 'default'}

async def execute_tool_action_async(tool_str: str) -> str:
    try:
        tools = extract_all_tools(tool_str)
        if not tools:
            tools = [tool_str.strip()]
        results_map = {}
        for t in tools:
            t_clean = t.strip()
            if t_clean.startswith('avatar:') or t_clean == 'avatar':
                pass
        try:
            await asyncio.to_thread(handle_tool, t_clean)
        except Exception:
            pass
        else:
            log.info(f'🔧 Tool from Web UI: {t_clean}')
    except Exception as e:
        log.error(f'Error in execute_tool_action: {e}')
        return f'[SYSTEM] Tool execution error: {e}'
    for t, res in results_map.items():
        if '[IMAGE:' in res:
            pass
    meaningful_results = []
    for t, res in results_map.items():
        if not res or not res.strip():
            continue
        is_err = 'error' in res.lower() or 'failed' in res.lower()
        if is_err:
            meaningful_results.append(f'[{t}] {res}')
        else:
            if is_silent(t):
                continue
            meaningful_results.append(res)
    if not meaningful_results:
        return ''
    if len(meaningful_results) == 1:
        return f'[SYSTEM] {meaningful_results[0]}'
    return f'[SYSTEM] Results: {' | '.join(meaningful_results)}'

def safe_read_memory(memory_path: str='memory.json') -> list:
    p = pathlib.Path(memory_path)
    if not p.exists() or p.stat().st_size == 0:
        return []
    for attempt in range(5):
        try:
            content = p.read_text(encoding='utf-8').strip()
            if not content:
                return []
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
            continue
        try:
            data = json.loads(content)
            if isinstance(data, list):
                return data
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
            continue
        try:
            pass
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
            continue
        return []
    return []

def safe_save_memory_list(memory_list: list, memory_path: str='memory.json') -> bool:
    p = pathlib.Path(memory_path)
    temp_dir = p.parent
    for attempt in range(5):
        try:
            import tempfile
            with tempfile.NamedTemporaryFile('w', dir=temp_dir, delete=False, encoding='utf-8') as f:
                json.dump(memory_list, f, ensure_ascii=False, indent=2)
                temp_name = f.name
            os.replace(temp_name, str(p))
        except PermissionError:
            time.sleep(0.05)
            continue
        except Exception:
            break
        return True
    try:
        p.write_text(json.dumps(memory_list, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        return False
    return True

def save_memory(user_text: str, mj_text: str) -> None:
    '''Append one turn to memory.json. Keeps last MEMORY_LIMIT messages.'''

    try:
        history = safe_read_memory('memory.json')
        ts = datetime.now().isoformat()
        history.append({'role': 'user', 'content': user_text.strip(), 'timestamp': ts})
        history.append({'role': 'assistant', 'content': mj_text.strip(), 'timestamp': ts})
        if len(history) > MEMORY_LIMIT:
            history = history[-MEMORY_LIMIT:]
        if safe_save_memory_list(history, 'memory.json'):
            log.debug(f'💾 Memory saved ({len(history)} msgs total)')
            return
        log.warning('⚠️ Memory save failed to write to file.')
        return
    except Exception as e:
        log.warning(f'⚠️  Memory save failed: {e}')

def transliterate_devanagari_to_roman(text: str) -> str:
    if not text:
        return text
    consonants = {'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n', 'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n', 'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h', 'ळ': 'l'}
    vowels = {'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo', 'ऋ': 'ri', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au'}
    matras = {'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au'}
    special = {'ं': 'n', 'ँ': 'n', 'ः': 'h'}
    nukta_map = {'ज': 'z', 'फ': 'f', 'ख': 'kh', 'ग': 'g', 'ड': 'r', 'ढ': 'rh'}
    result = []
    i = 0
    n = len(text)
    while i < n:
        char = text[i]
        is_nukta = False
        if i + 1 < n and text[i + 1] == '़':
            is_nukta = True
        if char in consonants:
            if is_nukta and char in nukta_map:
                base_sound = nukta_map[char]
                i += 1
            else:
                base_sound = consonants[char]
            next_idx = i + 1
            has_halant = False
            has_matra = False
            matra_sound = ''
            if next_idx < n:
                next_char = text[next_idx]
                if next_char == '्':
                    has_halant = True
                    i += 1
                elif next_char in matras:
                    has_matra = True
                    matra_sound = matras[next_char]
                    i += 1
            if has_halant:
                result.append(base_sound)
            elif has_matra:
                result.append(base_sound + matra_sound)
            else:
                is_end_of_word = True
                if next_idx < n:
                    next_char = text[next_idx]
                    if next_char.isalnum() or 'ऀ' <= next_char <= 'ॿ':
                        is_end_of_word = False
                if is_end_of_word:
                    result.append(base_sound)
                else:
                    result.append(base_sound + 'a')
        elif char in vowels:
            result.append(vowels[char])
        elif char in special:
            result.append(special[char])
        elif char == '़':
            pass
        elif char == '्':
            pass
        else:
            result.append(char)
        i += 1
    return ''.join(result)

def _save_to_windows_env(mapping: dict):
    '''Persist key=value pairs into HKCU\\Environment (Windows user env vars).
    Also updates os.environ for the current process and writes to local .env files.'''

    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE | winreg.KEY_READ)
        for k, v in mapping.items():
            if v is None:
                v = ''
            winreg.SetValueEx(key, k, 0, winreg.REG_SZ, str(v))
            os.environ[k] = str(v)
        winreg.CloseKey(key)
    except Exception as e:
        log.warning(f'Could not write to Windows env registry: {e}')
    try:
        try:
            import ctypes
            HWND_BROADCAST = 65535
            WM_SETTINGCHANGE = 26
            ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, 'Environment', 2, 1000, None)
        except Exception:
            pass
    except Exception as e:
        log.warning(f'Could not write to Windows env registry: {e}')
    for folder in pathlib.Path(_this_dir), pathlib.Path(_parent_dir):
        if not folder.exists():
            continue
        env_path = folder / '.env'
        if folder != pathlib.Path(_this_dir) and not env_path.exists():
            continue
        try:
            lines = []
            if env_path.exists():
                for line in env_path.read_text(encoding='utf-8').splitlines():
                    if line.strip() and not line.strip().startswith('#') and '=' in line:
                        k, v = line.split('=', 1)
                        if k.strip() in mapping:
                            continue
                    lines.append(line)
            for k, v in mapping.items():
                if v is not None:
                    lines.append(f'{k.strip()}={str(v).strip()}')
            env_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        except Exception as ex:
            log.warning(f'Could not write to .env file in {folder}: {ex}')
        continue

logging.basicConfig(level=logging.INFO, format='%(asctime)s  %(levelname)-7s  %(message)s', datefmt='%H:%M:%S')
log = logging.getLogger('NOVA-CUSTOM')
API_KEY = os.getenv('GOOGLE_API_KEY')
MODEL = 'gemini-2.5-flash-native-audio-preview-12-2025'
WS_URL = f'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={API_KEY}'
MIC_RATE = 16000
SPK_RATE = 24000
MIC_CHUNK = int(MIC_RATE * 0.02)
SPK_CHUNK = int(SPK_RATE * 0.05)
try:
    MIC_BOOST = float(os.getenv('MIC_BOOST', '1.2'))
except Exception:
    MIC_BOOST = 1.2
try:
    ECHO_TAIL_MS = int(os.getenv('ECHO_TAIL_MS', '280'))
except Exception:
    ECHO_TAIL_MS = 280
try:
    PROXIMITY_LIMIT = float(os.getenv('PROXIMITY_LIMIT', '70.0'))
except Exception:
    PROXIMITY_LIMIT = 70.0

class Speaker:
    '''
    Plays audio chunks locally via sounddevice. Exposes is_active() for echo cancellation.
    '''

    def __init__(self):
        self._q = BoundedTimeQueue(maxsize=1000, ttl_seconds=60.0)
        self._stop = threading.Event()
        self._playing = threading.Event()
        self._last_wrote = 0.0
        self._lock = threading.Lock()
        self.is_playing = False
        self.stream = None
        threading.Thread(target=self._run, daemon=True, name='Speaker-Player').start()
        log.info('🔊 Local Speaker ON (24 kHz) via sounddevice')

    def play(self, b64: str):
        try:
            raw_bytes = base64.b64decode(b64)
            self._q.put(raw_bytes)
            return
        except Exception as e:
            log.warning(f'Error decoding speaker play packet: {e}')

    def is_active(self) -> bool:
        '''True while MJ/NOVA is speaking or during echo tail.'''

        if self._playing.is_set() or not self._q.empty():
            return True
        with self._lock:
            tail_elapsed = time.time() - self._last_wrote
        return tail_elapsed < ECHO_TAIL_MS / 1000.0

    def stop(self):
        self._stop.set()
        self._playing.clear()
        if self.is_playing:
            self.is_playing = False
            safe_bridge_emit('speakingState', False)
        with self._lock:
            self._last_wrote = 0.0

    def clear(self):
        '''Clear the playback queue and reset playing state.'''

        self._q.flush()
        self._playing.clear()
        if self.is_playing:
            self.is_playing = False
            safe_bridge_emit('speakingState', False)
        with self._lock:
            self._last_wrote = 0.0

    def _run(self):
        global _ive_state
        try:
            self.stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype='int16')
            self.stream.start()
        except Exception as e:
            log.error(f'Failed to open speaker output stream: {e}')
        while not self._stop.is_set():
            try:
                _thread_heartbeats['playback_worker'] = time.time()
                chunk = self._q.get(timeout=0.05)
                if _ive_state in (IVEState.SLEEPING, IVEState.IDLE):
                    _ive_state = IVEState.ACTIVE
                if self.stream is None:
                    pass
                try:
                    self.stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype='int16')
                    self.stream.start()
                except Exception:
                    pass
                else:
                    if self.stream is not None:
                        if not self.is_playing:
                            self.is_playing = True
                            safe_bridge_emit('speakingState', True)
                        self._playing.set()
                        with self._lock:
                            pass
            except queue.Empty:
                if self.is_playing and time.time() - self._last_wrote > 0.4:
                    self._playing.clear()
                    self.is_playing = False
                    safe_bridge_emit('speakingState', False)
                    safe_bridge_emit('mouthUpdate', 0.0)
                    _ive_state = IVEState.IDLE
                if _ive_state == IVEState.IDLE and time.time() - self._last_wrote > 300.0:
                    _ive_state = IVEState.SLEEPING
                    log.info('💤 SLM: Nova Custom transitioning to Sleeping state. Running garbage sweep...')
                    import gc
                    gc.collect(2)
                if _ive_state == IVEState.SLEEPING and self.stream is not None:
                    dither = (np.random.normal(0, 1.0, 480) * 0.1).astype(np.int16).tobytes()
                    try:
                        self.stream.write(dither)
                    except Exception:
                        pass


class MicCapture:
    '''
    Captures mic at 16 kHz. Sends frames to Gemini ONLY when:
      1. Speaker.is_active() == False   (no echo)
      2. Frame has enough energy        (skip pure silence)
    Boosts gain by MIC_BOOST before encoding.
    '''

    ENERGY_FLOOR = 150
    def __init__(self, loop: asyncio.AbstractEventLoop, speaker: Speaker):
        self._loop = loop
        self._speaker = speaker
        self._q = AsyncBoundedTimeQueue(maxsize=5, ttl_seconds=3.0)
        self._stream = None
        self._sent = self._muted = self._silent = 0
        self._noise_level = 100.0
        self._active_device_name = ''
        self._monitor_task = None
        self._blacklisted_devices = set()
        self._max_rms_recent = 0.0
        self._active_chunks_count = 0
        self._calibrating = True
        self._calibration_chunks = []
        self._preferred_device_id = None
        self.response_in_progress = False
        self._noise_history = []
        self._noise_floor = 4.0
        self._dynamic_threshold = 20.0

    @property
    def queue(self):
        return self._q

    def start(self):
        try:
            self.start_internal()
            return
        except Exception as e:
            log.error(f'❌ Microphone initial startup failed: {e}')
            safe_bridge_emit('micChanged', False)
            asyncio.run_coroutine_threadsafe(self._async_retry_start(), self._loop)

    def clear_queue(self):
        def _do_clear():
            self._q.clear()

        if self._loop and self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(_do_clear)
                return
            except Exception:
                pass
        _do_clear()

    def put_audio(self, b64_audio: str):
        '''Thread-safe and loop-safe insertion into mic queue with Butterworth filter and dynamic VAD.'''

        global _ive_state
        if _ive_state == IVEState.SLEEPING:
            _ive_state = IVEState.ACTIVE
        try:
            raw_bytes = base64.b64decode(b64_audio)
            samples = np.frombuffer(raw_bytes, dtype=np.int16)
            filtered = apply_butterworth_filter(samples)
            rms = np.sqrt(np.mean(filtered.astype(np.float32) ** 2)) if len(filtered) > 0 else 0.0
            self._noise_history.append(rms)
            if len(self._noise_history) > 100:
                self._noise_history.pop(0)
            sorted_noise = sorted(self._noise_history)
            n_noise_frames = max(1, len(sorted_noise) // 5)
            self._noise_floor = float(np.mean(sorted_noise[:n_noise_frames]))
            self._dynamic_threshold = float(np.clip(self._noise_floor * 1.8, 40.0, 350.0))
            if rms >= self._dynamic_threshold:
                b64_filtered = base64.b64encode(filtered.tobytes()).decode('utf-8')
                def _do_put():
                    self._q.put_nowait(b64_filtered)

                if self._loop and self._loop.is_running():
                    pass
            try:
                self._loop.call_soon_threadsafe(_do_put)
            except Exception:
                pass
            else:
                return
        except Exception as e:
            log.warning(f'Error in MicCapture.put_audio: {e}')

    def start_internal(self):
        self.clear_queue()
        self._sent = 0
        self._muted = 0
        self._silent = 0
        self._max_rms_recent = 0.0
        self._active_chunks_count = 0
        self._calibrating = True
        self._calibration_chunks = []
        self._stream = 'web_stream'
        self._active_device_name = 'Browser Microphone'
        log.info('🎙️ Browser Microphone stream proxy active.')
        safe_bridge_emit('micChanged', True)

    async def _async_retry_start(self):
        if getattr(self, '_retrying', False):
            return
        self._retrying = True
        log.info('🔁 Microphone retry loop started. Retrying every 3 seconds...')
        try:
            if not mic_paused and not self._stream:
                await asyncio.sleep(3.0)
                if mic_paused or self._stream:
                    pass
                else:
                    log.debug('Attempting to reconnect microphone...')
                    try:
                        self.start_internal()
                        if self._stream:
                            log.info('🎙️ Microphone successfully reconnected!')
                        elif not mic_paused and not self._stream:
                            pass
                    except Exception:
                        pass
        finally:
            self._retrying = False

    async def _device_monitor_loop(self):
        log.debug('🎙️ Microphone device monitor loop started.')
        consecutive_silent_checks = 0
        await asyncio.sleep(4.0)
        if mic_paused or not self._stream:
            consecutive_silent_checks = 0
        new_name = await self._loop.run_in_executor(None, self._get_default_mic_name_subprocess)
        if not new_name:
            pass
        blacklist = getattr(self, '_blacklisted_devices', set())
        if hasattr(self, '_active_device_name') and self._active_device_name and new_name != self._active_device_name and new_name not in blacklist:
            log.info(f"🎙️ Default microphone changed from '{self._active_device_name}' to '{new_name}'. Restarting stream...")
            self._restart_stream()
            consecutive_silent_checks = 0
        if hasattr(self, '_active_chunks_count') and self._active_chunks_count >= 50:
            if self._max_rms_recent < 0.01:
                consecutive_silent_checks += 1
                log.warning(f"🎙️ Flatline silence/dead microphone detected on '{self._active_device_name}' (max RMS: {self._max_rms_recent:.4f}, active chunks: {self._active_chunks_count}). Check count: {consecutive_silent_checks}/2")
            else:
                consecutive_silent_checks = 0
        else:
            consecutive_silent_checks = 0
        self._max_rms_recent = 0.0
        self._active_chunks_count = 0
        if consecutive_silent_checks >= 2:
            log.error(f"❌ Microphone '{self._active_device_name}' seems dead (sending only silence). Blacklisting and switching...")
            if self._active_device_name:
                self._blacklisted_devices.add(self._active_device_name)
            consecutive_silent_checks = 0
            self._restart_stream()

    def _get_default_mic_name_subprocess(self):
        try:
            import sounddevice as sd
            idx = sd.default.device[0]
            if idx >= 0:
                return sd.query_devices(idx)['name']
        except Exception:
            pass
        return ''

    def _restart_stream(self):
        self._loop.call_soon_threadsafe(self._do_restart)

    def _do_restart(self):
        log.info('🎙️ Restarting microphone stream for new default source...')
        self.pause()
        self.resume()

    def switch_to_device(self, device_id: int):
        self._preferred_device_id = device_id
        self._restart_stream()

    def stop(self):
        log.info(f'🎙️  Mic stats — sent:{self._sent}  muted(echo):{self._muted}  silent:{self._silent}')
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
                return
            except Exception:
                pass

    def pause(self):
        global mic_paused
        mic_paused = True
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
                self._stream = None
                log.info('🎙️ Mic Capture paused (stream released)')
            except Exception as e:
                log.warning(f'Error pausing mic stream: {e}')

    def resume(self):
        global mic_paused
        mic_paused = False
        if not self._stream:
            self.start()


async def sys_info_broadcaster():
    SysInfo = None
    for mod_name in ('ui_custom', 'ui_nova_custom', 'ui_nova', 'ui'):
        if mod_name in sys.modules:
            try:
                mod = sys.modules[mod_name]
                SysInfo = getattr(mod, 'SysInfo', None)
                if SysInfo:
                    break
            except Exception:
                pass
            continue
    if not SysInfo:
        for name in ('ui_custom', 'ui_nova_custom', 'ui_nova', 'ui'):
            try:
                mod = __import__(name, fromlist=['SysInfo'])
                SysInfo = getattr(mod, 'SysInfo', None)
                if SysInfo:
                    break
            except ImportError:
                continue
    if not SysInfo:
        log.warning('⚠️ Could not locate SysInfo module for system stats broadcasting.')
        return
    try:
        if connected_clients:
            info = SysInfo.as_dict()
            await async_bridge_emit('sysUpdate', info)
    except Exception as ex:
        log.warning(f'Error in sys_info_broadcaster: {ex}')
    await asyncio.sleep(2.0)

async def run_session():
    SessionState.session_loop = asyncio.get_event_loop()
    loop = SessionState.session_loop
    if not SessionState.drain_task_started:
        SessionState.drain_task_started = True
        asyncio.create_task(drain_emit_queue())
    speaker = Speaker()
    SessionState.speaker_instance = speaker
    mic = MicCapture(loop, speaker)
    SessionState.mic_instance = mic
    log.info('🚀 Web-based Nova voice engine background event loop active.')
    try:
        await asyncio.sleep(3600)
    except asyncio.CancelledError:
        log.info('Background session loop cancelled.')

def start_ws_server():
    '''
    Starts ONLY the WebSocket bridge server (and sys_info broadcaster).
    Does NOT connect to Gemini. Call this always on startup so the
    browser can connect and receive the activation/setup screens.
    After activation, call start_background() to start the full session.
    '''

    if SessionState.ws_server_started:
        return
    SessionState.ws_server_started = True
    threading.Thread(target=prefetch_briefing_worker, daemon=True, name='Prefetch-Briefing').start()
    async def _ws_only():
        import websockets
        SessionState.session_loop = asyncio.get_running_loop()
        if SessionState.ws_port is None:
            def find_free_port():
                import socket
                s = socket.socket()
                s.bind(('', 0))
                port = s.getsockname()[1]
                s.close()
                return port

            SessionState.ws_port = find_free_port()
        log.info(f'🔌 Starting UI WebSocket bridge on port {SessionState.ws_port}...')
        async with websockets.serve(ws_handler, 'localhost', SessionState.ws_port):
            SessionState.drain_task_started = True
            asyncio.create_task(drain_emit_queue())
            asyncio.create_task(sys_info_broadcaster())
            log.info(f'✅ WS bridge ready at ws://localhost:{SessionState.ws_port}')
            await asyncio.Future()

    def _run():
        try:
            asyncio.run(_ws_only())
            return
        except Exception as e:
            log.error(f'WS bridge thread error: {e}', exc_info=True)

    t = threading.Thread(target=_run, daemon=True, name='Nova-WS-Bridge')
    t.start()
    return t

def start_background() -> threading.Thread:
    '''UI se call hota hai — session background thread mein start karta hai. Guarded: runs ONCE only.'''

    if SessionState.session_started:
        log.warning('⚠️ start_background() called again — session already running. Ignoring.')
        return
    SessionState.session_started = True
    try:
        from Tools.reminder import start_reminder_thread
        start_reminder_thread()
    except Exception as e:
        log.warning(f'Reminder thread: {e}')
    try:
        from Tools.scheduler import start_scheduler_thread
        start_scheduler_thread()
    except Exception as e:
        log.warning(f'Scheduler thread: {e}')
    def _run():
        try:
            asyncio.run(run_session())
            return
        except Exception as e:
            log.error(f'Session thread crashed: {e}', exc_info=True)

    t = threading.Thread(target=_run, daemon=True, name='Nova-Session')
    t.start()
    log.info('🔄 Nova Custom session started in background')
    return t

if __name__ == '__main__':
    if API_KEY == 'YOUR_GEMINI_API_KEY_HERE':
        print('⚠️  API_KEY set karo (line 43)')
        raise SystemExit(1)
    print(f'\n╔══════════════════════════════════════════════════════╗\n║   NOVA — Windows Voice Assistant  🎙️  v4              ║\n║   Mic boost    : ×{MIC_BOOST:<4}                            ║\n║   Echo tail    : {ECHO_TAIL_MS} ms                          ║\n║   Energy floor : {MicCapture.ENERGY_FLOOR}                            ║\n║   Tools        : Desktop · Edge Search · Lock PC    ║\n║   Ctrl+C       : stop                               ║\n╚══════════════════════════════════════════════════════╝\n')
    try:
        asyncio.run(run_session())
    except KeyboardInterrupt:
        try:
            print('\n[Stop] Bye boss!')
        except Exception:
            pass
# WARNING: Decompyle incomplete
