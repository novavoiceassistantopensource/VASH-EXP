'''
core/tools/common/workflow_recorder.py — Smart Routine & Workflow Macro Recorder for MJ.
Monitors user desktop interactions, launched applications, active windows, and system settings
during a live recording session, and converts them automatically into executable MJ Automation Routines.
'''

import os
import sys
import time
import ctypes
import logging
import threading
from typing import (List, Dict, Any, Optional)
try:
    import psutil
except ImportError:
    psutil = None
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Core.Tools.WorkflowRecorder')
user32 = ctypes.windll.user32 if sys.platform == 'win32' else None
KNOWN_EXE_MAP = {'code.exe': {'tool': 'open_app:code', 'label': 'Open VS Code', 'icon': 'Code'}, 'chrome.exe': {'tool': 'open_app:chrome', 'label': 'Open Google Chrome', 'icon': 'Globe'}, 'msedge.exe': {'tool': 'open_app:msedge', 'label': 'Open Microsoft Edge', 'icon': 'Globe'}, 'brave.exe': {'tool': 'open_app:brave', 'label': 'Open Brave Browser', 'icon': 'Globe'}, 'firefox.exe': {'tool': 'open_app:firefox', 'label': 'Open Firefox', 'icon': 'Globe'}, 'spotify.exe': {'tool': 'open_app:spotify', 'label': 'Open Spotify', 'icon': 'Music'}, 'whatsapp.exe': {'tool': 'open_app:whatsapp', 'label': 'Open WhatsApp', 'icon': 'MessageSquare'}, 'discord.exe': {'tool': 'open_app:discord', 'label': 'Open Discord', 'icon': 'MessageCircle'}, 'telegram.exe': {'tool': 'open_app:telegram', 'label': 'Open Telegram', 'icon': 'MessageCircle'}, 'notepad.exe': {'tool': 'open_app:notepad', 'label': 'Open Notepad', 'icon': 'AppWindow'}, 'calc.exe': {'tool': 'open_app:calc', 'label': 'Open Calculator', 'icon': 'Calculator'}, 'calculatorapp.exe': {'tool': 'open_app:calc', 'label': 'Open Calculator', 'icon': 'Calculator'}, 'cmd.exe': {'tool': 'open_app:cmd', 'label': 'Open Command Prompt', 'icon': 'AppWindow'}, 'wt.exe': {'tool': 'open_app:cmd', 'label': 'Open Windows Terminal', 'icon': 'AppWindow'}, 'powershell.exe': {'tool': 'open_app:powershell', 'label': 'Open PowerShell', 'icon': 'AppWindow'}, 'taskmgr.exe': {'tool': 'open_app:taskmgr', 'label': 'Open Task Manager', 'icon': 'Activity'}, 'vlc.exe': {'tool': 'open_app:vlc', 'label': 'Open VLC Media Player', 'icon': 'Music'}, 'slack.exe': {'tool': 'open_app:slack', 'label': 'Open Slack', 'icon': 'MessageSquare'}, 'obs64.exe': {'tool': 'open_app:obs', 'label': 'Open OBS Studio', 'icon': 'AppWindow'}, 'figma.exe': {'tool': 'open_app:figma', 'label': 'Open Figma', 'icon': 'AppWindow'}, 'notion.exe': {'tool': 'open_app:notion', 'label': 'Open Notion', 'icon': 'AppWindow'}}
IGNORED_PROCESSES = {'dwm.exe', 'python.exe', 'conhost.exe', 'lockapp.exe', 'pythonw.exe', 'explorer.exe', 'taskhostw.exe', 'searchhost.exe', 'system idle process', 'shellexperiencehost.exe', 'applicationframehost.exe', 'startmenuexperiencehost.exe', 'system'}

class WorkflowRecorder:
    '''Thread-safe background tracker that captures desktop workflow actions.'''

    def __init__(self):
        self._is_recording = False
        self._thread = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._recorded_steps = []
        self._seen_tools = set()
        self._start_time = 0.0

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def start_recording(self) -> Dict[str, Any]:
        with self._lock:
            if self._is_recording:
                return {'success': True, 'message': 'Recording already in progress.', 'steps': self._recorded_steps}
            self._is_recording = True
            self._recorded_steps = []
            self._seen_tools = set()
            self._start_time = time.time()
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._monitor_loop, daemon=True, name='WorkflowRecorderThread')
            self._thread.start()
            log.info('🔴 [WorkflowRecorder] Recording session started.')
            safe_bridge_emit('workflowRecordingState', {'is_recording': True, 'steps_count': 0})
            return {'success': True, 'message': 'Workflow recording started. Perform actions on your PC.', 'steps': []}

    def stop_recording(self) -> Dict[str, Any]:
        with self._lock:
            if not self._is_recording:
                return {'success': False, 'message': 'No recording in progress.', 'steps': []}
            self._is_recording = False
            self._stop_event.set()
            log.info(f'⏹️ [WorkflowRecorder] Recording stopped. Total steps captured: {len(self._recorded_steps)}')
            safe_bridge_emit('workflowRecordingState', {'is_recording': False, 'steps_count': len(self._recorded_steps)})
            return {'success': True, 'message': f'Recording complete. Captured {len(self._recorded_steps)} workflow actions.', 'steps': list(self._recorded_steps)}

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {'is_recording': self._is_recording, 'steps': list(self._recorded_steps), 'steps_count': len(self._recorded_steps), 'elapsed_seconds': int(time.time() - self._start_time) if self._is_recording else 0}

    def _monitor_loop(self):
        last_exe = None
        while not self._stop_event.is_set():
            try:
                current_info = self._get_active_window_info()
                if current_info and current_info.get('exe'):
                    exe = current_info['exe'].lower()
                    if exe not in IGNORED_PROCESSES and exe != last_exe:
                        last_exe = exe
                        self._process_detected_app(exe, current_info.get('title', ''))
            except Exception as e:
                log.debug(f'[WorkflowRecorder] Monitor error: {e}')
            time.sleep(0.6)

    def _get_active_window_info(self) -> Optional[Dict[str, Any]]:
        if not user32 or not psutil:
            return
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return
        length = user32.GetWindowTextLengthW(hwnd)
        title = ''
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return
        try:
            proc = psutil.Process(pid.value)
            return {'title': title, 'exe': proc.name(), 'pid': pid.value}
        except Exception:
            return

    def _process_detected_app(self, exe: str, title: str):
        with self._lock:
            mapping = KNOWN_EXE_MAP.get(exe)
            if mapping:
                tool_cmd = mapping['tool']
                label = mapping['label']
                icon = mapping['icon']
            else:
                stem = exe.replace('.exe', '').capitalize()
                tool_cmd = f'open_app:{stem}'
                label = f'Open {stem}'
                icon = 'AppWindow'
            if tool_cmd in self._seen_tools:
                return
            self._seen_tools.add(tool_cmd)
            step_item = {'tool': tool_cmd, 'label': label, 'icon': icon, 'detected_at': time.strftime('%H:%M:%S')}
            self._recorded_steps.append(step_item)
            log.info(f'✨ [WorkflowRecorder] Captured step: {label} ({tool_cmd})')
            safe_bridge_emit('workflowStepRecorded', step_item, len(self._recorded_steps))


recorder_instance = WorkflowRecorder()
workflow_recorder = recorder_instance
