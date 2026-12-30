'''
core/events/whatsapp_listener.py — Windows Notification Listener & Event Ingestion Service.
Uses Windows WinRT UserNotificationListener to capture real WhatsApp notifications.
'''

import os
import json
import time
import logging
import threading
import subprocess
from pathlib import Path
from typing import (Callable, Optional, Dict, Any)
log = logging.getLogger('Eleven.Events.Listener')
SCRIPT_PATH = Path(__file__).parent / 'notif_listener.ps1'

class WhatsAppEventListener:
    '''
    Subprocess-based persistent Windows Notification Listener.
    Reads notifications in real-time and forwards parsed JSON objects to on_notification callback.
    '''

    def __init__(self, on_notification: Optional[Callable[[Dict[str, Any]], None]]=None):
        self.on_notification = on_notification
        self.running = False
        self.process = None
        self._thread = None
        self._lock = threading.Lock()
        self.is_ready = False
        self.last_access_status = 'Unknown'

    def start(self):
        '''Starts the listener background thread.'''

        with self._lock:
            if self.running:
                return
            self.running = True
            self._thread = threading.Thread(target=self._worker_loop, daemon=True, name='WA-NotifListener')
            self._thread.start()
            log.info('🚀 WhatsApp Notification Listener started.')

    def stop(self):
        '''Stops the listener background thread and terminates PowerShell subprocess.'''

        with self._lock:
            self.running = False
            if self.process:
                try:
                    self.process.terminate()
                    self.process.kill()
                except Exception:
                    pass
                self.process = None
            self.is_ready = False
            log.info('🛑 WhatsApp Notification Listener stopped.')

    def _worker_loop(self):
        '''Background loop managing PowerShell subprocess lifetime.'''

        while self.running:
            try:
                cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT_PATH)]
                self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                log.info('📡 Windows Notification Listener daemon connected.')
                for line in self.process.stdout:
                    if not self.running:
                        break
                    line_str = line.strip()
                    if not line_str or not line_str.startswith('{'):
                        continue
                try:
                    data = json.loads(line_str)
                    evt_type = data.get('event')
                    if evt_type == 'ready':
                        self.is_ready = True
                        self.last_access_status = data.get('access', 'Allowed')
                        log.info(f'✅ Notification Listener Access: {self.last_access_status}')
                    elif evt_type == 'notification':
                        if self.on_notification:
                            self.on_notification(data)
                    elif evt_type == 'error':
                        log.warning(f'Notification listener reported error: {data.get('message')}')
                except json.JSONDecodeError:
                    pass
                except Exception as e:
                    log.error(f'Error handling notification event: {e}', exc_info=True)
                else:
                    if self.process:
                        self.process.wait()
            except Exception as ex:
                log.error(f'Exception in notification listener loop: {ex}')
                try:
                    cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT_PATH)]
                    self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                    log.info('📡 Windows Notification Listener daemon connected.')
                    for line in self.process.stdout:
                        if not self.running:
                            break
                        line_str = line.strip()
                        if not line_str or not line_str.startswith('{'):
                            continue
                    if self.process:
                        self.process.wait()
                except Exception as ex:
                    log.error(f'Exception in notification listener loop: {ex}')
            if self.running:
                time.sleep(2.0)

    def simulate_event(self, sender: str, message: str, raw_id: Optional[str]=None):
        '''
        Developer test event injection.
        Injects a simulated event through the EXACT same notification processing pipeline.
        '''

        log.info(f"🧪 [WA] TEST_EVENT_DETECTED sender='{sender}' message='{message}'")
        raw_event = {'event': 'notification', 'id': raw_id or f'test_{int(time.time() * 1000)}', 'app': 'WhatsApp', 'app_id': 'WhatsApp.exe', 'title': sender, 'body': message, 'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'is_test': True}
        if self.on_notification:
            self.on_notification(raw_event)


