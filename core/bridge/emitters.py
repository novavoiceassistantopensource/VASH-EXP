'''
core/bridge/emitters.py — Serialized, thread-safe WebSocket emitters and queue drainer.
Priority queue ensures critical events (chatUpdate, transcriptUpdate) are never dropped.
'''

import time
import json
import queue
import asyncio
import logging
import sounddevice as sd
from core.context.session_context import get_session
log = logging.getLogger('Core.Bridge.Emitters')
_HIGH_PRIORITY_EVENTS = {'skipAd', 'taskStep', 'playVideo', 'wakeState', 'chatUpdate', 'closeVideo', 'micChanged', 'taskUpdate', 'voiceState', 'systemState', 'audioDevices', 'networkState', 'toolProgress', 'visionResult', 'briefingState', 'edgeGlowState', 'thoughtUpdate', 'displayContent', 'screenAnalysis', 'activationStatus', 'transcriptUpdate', 'audioInputDevices', 'directednessState', 'audioOutputDevices'}

async def safe_ws_send(ws, data):
    '''Sends data to a WebSocket connection, serialized by a lock to prevent concurrent write collisions on Windows.'''

    session = get_session()
    lock = session.get_ws_lock(ws)
    try:
        async with lock:
            await ws.send(data)
    except Exception:
        pass

def safe_bridge_emit(signal_name: str, *args):
    '''Thread-safe emit: pushes event into session queues; the async drain task sends it.'''

    session = get_session()
    if not session.connected_clients:
        return
    if signal_name == 'mouthUpdate':
        if session.emit_queue.qsize() > 80:
            return
        now = time.monotonic()
        if now - session.last_mouth_emit < 0.033:
            return
        session.last_mouth_emit = now
    msg = json.dumps({'event': signal_name, 'args': list(args)})
    if signal_name in _HIGH_PRIORITY_EVENTS:
        try:
            session.priority_emit_queue.put_nowait(msg)
        except queue.Full:
            pass
        return
    try:
        session.emit_queue.put_nowait(msg)
    except queue.Full:
        return

async def async_bridge_emit(signal_name: str, *args):
    '''Async route through appropriate queue for serialized dispatch.'''

    session = get_session()
    if not session.connected_clients:
        return
    msg = json.dumps({'event': signal_name, 'args': list(args)})
    if signal_name in _HIGH_PRIORITY_EVENTS:
        try:
            session.priority_emit_queue.put_nowait(msg)
        except queue.Full:
            pass
        return
    try:
        session.emit_queue.put_nowait(msg)
    except queue.Full:
        return

async def drain_emit_queue():
    '''
    Long-running task: serializes all bridge events onto the event loop.
    Priority queue (transcriptUpdate, chatUpdate, status) is drained first.
    '''

    session = get_session()
    while True:
        try:
            batch = []
            try:
                while len(batch) < 32:
                    batch.append(session.priority_emit_queue.get_nowait())
            except queue.Empty:
                pass
            try:
                while len(batch) < 64:
                    batch.append(session.emit_queue.get_nowait())
            except queue.Empty:
                pass

            if batch:
                clients = list(getattr(session, 'connected_clients', []) or [])
                filtered_batch = []
                latest_mouth = None
                latest_sys = None
                for msg in batch:
                    try:
                        parsed = json.loads(msg)
                        evt = parsed.get('event') if isinstance(parsed, dict) else None
                        if evt == 'mouthUpdate':
                            latest_mouth = msg
                        elif evt == 'sysUpdate':
                            latest_sys = msg
                        else:
                            filtered_batch.append(msg)
                    except Exception:
                        filtered_batch.append(msg)

                if latest_sys:
                    filtered_batch.append(latest_sys)
                if latest_mouth:
                    filtered_batch.append(latest_mouth)

                if filtered_batch and clients:
                    payload = ''.join((m if m.endswith('\n') else m + '\n' for m in filtered_batch))
                    for ws in clients:
                        await safe_ws_send(ws, payload)
                await asyncio.sleep(0.01)
            else:
                await asyncio.sleep(0.03)
        except asyncio.CancelledError:
            break
        except Exception as e:
            log.warning(f'drain_emit_queue error: {e}')
            await asyncio.sleep(0.05)

def get_audio_devices_data():
    '''Returns structured dict of all input and output devices.'''

    session = get_session()
    inputs = []
    outputs = []
    try:
        all_devices = sd.query_devices()
        apis = sd.query_hostapis()
        active_in_name = getattr(session.mic_instance, '_active_device_name', '') if session.mic_instance else ''
        pref_in_id = getattr(session.mic_instance, '_preferred_device_id', None) if session.mic_instance else None
        default_in_idx = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else 0
        active_out_name = getattr(session.speaker, '_active_device_name', '') if hasattr(session, 'speaker') and session.speaker else ''
        pref_out_id = getattr(session.speaker, '_preferred_device_id', None) if hasattr(session, 'speaker') and session.speaker else None
        default_out_idx = sd.default.device[1] if isinstance(sd.default.device, (list, tuple)) and len(sd.default.device) > 1 else 1
        for idx, dev in enumerate(all_devices):
            api_idx = dev.get('hostapi', 0)
            api_name = apis[api_idx].get('name', '') if 0 <= api_idx < len(apis) else ''
            if 'wdm-ks' in api_name.lower():
                continue
            if dev.get('max_input_channels', 0) > 0:
                is_active = idx == pref_in_id if pref_in_id is not None else dev.get('name') == active_in_name if active_in_name else idx == default_in_idx
                inputs.append({'id': idx, 'name': dev.get('name'), 'api': api_name, 'channels': dev.get('max_input_channels', 0), 'is_active': is_active})
            if not dev.get('max_output_channels', 0) > 0:
                continue
            is_active = idx == pref_out_id if pref_out_id is not None else dev.get('name') == active_out_name if active_out_name else idx == default_out_idx
            outputs.append({'id': idx, 'name': dev.get('name'), 'api': api_name, 'channels': dev.get('max_output_channels', 0), 'is_active': is_active})
            continue
    except Exception as e:
        log.error(f'Error querying audio devices: {e}')
    return {'inputs': inputs, 'outputs': outputs, 'input': inputs, 'output': outputs}

def broadcast_audio_devices():
    '''Queries input and output audio devices and broadcasts list to UI.'''

    try:
        data = get_audio_devices_data()
        safe_bridge_emit('audioInputDevices', data['inputs'])
        safe_bridge_emit('audioOutputDevices', data['outputs'])
        safe_bridge_emit('audioDevices', data)
        return
    except Exception as e:
        log.error(f'Error broadcasting audio devices: {e}')

# WARNING: Decompyle incomplete
