'''
core/ui/desktop_edge_glow.py — Standalone full-screen desktop border glow overlay.
Runs in its own process or thread, listens to WebSocket events, and draws a sleek,
subtle, professional border glow across the entire laptop screen.
Seamlessly follows the voice lifecycle with continuous, uninterrupted visual feedback.
'''

import sys
import os
import json
import math
import time
import asyncio
import logging
import threading
from typing import Optional
try:
    from PyQt5.QtCore import (Qt, QTimer, QRectF)
    from PyQt5.QtGui import (QPainter, QColor, QPen, QLinearGradient, QRadialGradient, QBrush)
    from PyQt5.QtWidgets import QApplication, QWidget
    import win32gui
    import win32con
    import websockets
    _HAVE_DEPS = True
except ImportError:
    _HAVE_DEPS = False
log = logging.getLogger('DesktopEdgeGlow')

class DesktopEdgeGlowOverlay(QWidget):
    '''
    Sleek, transparent, click-through, always-on-top border glow for full laptop screen.
    Maintains a continuous ambient presence during Idle/Vosk listening and smoothly
    intensifies on Wake Word detection, Gemini connection, and voice conversations.
    '''

    def __init__(self):
        super().__init__()
        self.state = 'standby'
        self.master_alpha = 0.0
        self.target_alpha = 0.0
        self.pulse_phase = 0.0
        self.shimmer_phase = 0.0
        self.bloom_progress = 0.0
        self.is_blooming = False
        self.last_update = time.time()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        desktop = QApplication.desktop()
        geom = desktop.screenGeometry()
        self.setGeometry(geom)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate_and_repaint)
        self.timer.start(16)

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            extended_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, extended_style | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_LAYERED | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE)
            return
        except Exception as e:
            log.debug(f'Win32 click-through setup error: {e}')

    def update_state(self, new_state: str):
        if not new_state:
            return
        clean_state = new_state.lower().strip()
        log.info(f'✨ Desktop Edge Glow State -> {clean_state} (previous={self.state})')
        self.state = clean_state
        if clean_state in ('standby', 'idle', 'sleep', 'listening_wake', 'vosk_listening', 'off', 'closed', 'exit', 'disabled'):
            self.target_alpha = 0.0
            self.is_blooming = False
            return
        if clean_state in ('waking', 'wake_detected'):
            self.target_alpha = 1.0
            self.bloom_progress = 0.0
            self.is_blooming = True
            return
        if clean_state in ('connecting', 'gemini_connecting'):
            self.target_alpha = 0.85
            return
        if clean_state in ('active', 'listening', 'ready'):
            self.target_alpha = 0.75
            return
        if clean_state in ('user_speaking',):
            self.target_alpha = 0.95
            return
        if clean_state in ('thinking', 'processing', 'tool_executing', 'assistant_thinking'):
            self.target_alpha = 0.85
            return
        if clean_state in ('assistant_speaking', 'speaking', 'greeting', 'briefing'):
            self.target_alpha = 0.95
            return
        self.target_alpha = 0.75

    def _animate_and_repaint(self):
        now = time.time()
        dt = min(0.05, now - self.last_update)
        self.last_update = now
        alpha_speed = 4.5 if self.target_alpha > self.master_alpha else 2.2
        if self.master_alpha < self.target_alpha:
            self.master_alpha = min(self.target_alpha, self.master_alpha + alpha_speed * dt)
        elif self.master_alpha > self.target_alpha:
            self.master_alpha = max(self.target_alpha, self.master_alpha - alpha_speed * dt)
        if self.state in ('standby', 'idle', 'sleep'):
            speed_mult = 0.75
        elif self.state in ('connecting', 'gemini_connecting'):
            speed_mult = 1.6
        elif self.state == 'assistant_speaking':
            speed_mult = 1.1
        elif self.state == 'user_speaking':
            speed_mult = 1.8
        elif self.state in ('thinking', 'processing', 'tool_executing'):
            speed_mult = 1.5
        else:
            speed_mult = 1.0
        self.pulse_phase = (self.pulse_phase + dt * 2.2 * speed_mult) % (2 * math.pi)
        self.shimmer_phase = (self.shimmer_phase + dt * 1.2 * speed_mult) % (2 * math.pi)
        if self.is_blooming:
            self.bloom_progress += dt * 1.4
            if self.bloom_progress >= 1.0:
                self.bloom_progress = 1.0
                self.is_blooming = False
                if self.state in ('waking', 'wake_detected'):
                    self.state = 'connecting'
                    self.target_alpha = 0.85
        if self.master_alpha > 0.005:
            self.update()

    def paintEvent(self, event):
        if self.master_alpha <= 0.005:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        alpha = self.master_alpha
        pulse = 0.5 + 0.5 * math.sin(self.pulse_phase)
        shimmer = 0.5 + 0.5 * math.sin(self.shimmer_phase)
        if self.state in ('standby', 'idle', 'sleep'):
            glow_depth = 12.0 + 4.0 * pulse
            border_width = 2.2
            c_pink = QColor(255, 143, 171, int(150 * alpha))
            c_cyan = QColor(92, 225, 230, int(160 * alpha))
            c_lav = QColor(195, 157, 254, int(155 * alpha))
            c_blue = QColor(100, 210, 255, int(160 * alpha))
            rim_alpha = int(95 * alpha)
        elif self.state in ('waking', 'wake_detected'):
            bloom = math.sin(min(1.0, self.bloom_progress) * math.pi)
            glow_depth = 24.0 + 14.0 * bloom
            border_width = 4.0
            c_pink = QColor(255, 120, 180, int(255 * alpha))
            c_cyan = QColor(80, 245, 255, int(255 * alpha))
            c_lav = QColor(210, 160, 255, int(255 * alpha))
            c_blue = QColor(90, 220, 255, int(255 * alpha))
            rim_alpha = int(160 * alpha)
        elif self.state in ('connecting', 'gemini_connecting'):
            glow_depth = 18.0 + 6.0 * pulse
            border_width = 3.2
            c_pink = QColor(255, 135, 175, int(220 * alpha))
            c_cyan = QColor(95, 235, 245, int(235 * alpha))
            c_lav = QColor(200, 160, 255, int(230 * alpha))
            c_blue = QColor(115, 215, 255, int(230 * alpha))
            rim_alpha = int(130 * alpha)
        elif self.state in ('user_speaking',):
            glow_depth = 18.0 + 5.0 * pulse
            border_width = 3.2
            c_pink = QColor(255, 110, 165, int(255 * alpha))
            c_cyan = QColor(70, 240, 255, int(255 * alpha))
            c_lav = QColor(215, 165, 255, int(255 * alpha))
            c_blue = QColor(85, 225, 255, int(255 * alpha))
            rim_alpha = int(140 * alpha)
        elif self.state in ('thinking', 'processing', 'tool_executing', 'assistant_thinking'):
            glow_depth = 18.0 + 5.0 * shimmer
            border_width = 3.0
            c_pink = QColor(255, 150, 120, int(235 * alpha))
            c_cyan = QColor(90, 235, 250, int(240 * alpha))
            c_lav = QColor(190, 150, 255, int(245 * alpha))
            c_blue = QColor(100, 210, 255, int(235 * alpha))
            rim_alpha = int(130 * alpha)
        elif self.state in ('assistant_speaking', 'speaking', 'greeting', 'briefing'):
            glow_depth = 18.0 + 4.0 * pulse
            border_width = 3.2
            c_pink = QColor(255, 143, 171, int(240 * alpha))
            c_cyan = QColor(103, 232, 249, int(240 * alpha))
            c_lav = QColor(195, 157, 254, int(245 * alpha))
            c_blue = QColor(128, 202, 255, int(240 * alpha))
            rim_alpha = int(125 * alpha)
        else:
            glow_depth = 15.0 + 4.0 * pulse
            border_width = 2.8
            c_pink = QColor(255, 143, 171, int(190 * alpha))
            c_cyan = QColor(92, 225, 230, int(200 * alpha))
            c_lav = QColor(195, 157, 254, int(195 * alpha))
            c_blue = QColor(100, 210, 255, int(200 * alpha))
            rim_alpha = int(110 * alpha)
        gt = QLinearGradient(0, 0, 0, glow_depth)
        gt.setColorAt(0.0, QColor(c_pink.red(), c_pink.green(), c_pink.blue(), rim_alpha))
        gt.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, 0, w, glow_depth), QBrush(gt))
        gb = QLinearGradient(0, h, 0, h - glow_depth)
        gb.setColorAt(0.0, QColor(c_cyan.red(), c_cyan.green(), c_cyan.blue(), rim_alpha))
        gb.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, h - glow_depth, w, glow_depth), QBrush(gb))
        gl = QLinearGradient(0, 0, glow_depth, 0)
        gl.setColorAt(0.0, QColor(c_lav.red(), c_lav.green(), c_lav.blue(), rim_alpha))
        gl.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, 0, glow_depth, h), QBrush(gl))
        gr = QLinearGradient(w, 0, w - glow_depth, 0)
        gr.setColorAt(0.0, QColor(c_blue.red(), c_blue.green(), c_blue.blue(), rim_alpha))
        gr.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(w - glow_depth, 0, glow_depth, h), QBrush(gr))
        corner_r = glow_depth * 1.8
        for cx, cy, color in (0, 0, c_pink), (w, 0, c_lav), (0, h, c_blue), (w, h, c_cyan):
            rad = QRadialGradient(cx, cy, corner_r)
            rad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), int(rim_alpha * 1.25)))
            rad.setColorAt(0.5, QColor(color.red(), color.green(), color.blue(), int(rim_alpha * 0.4)))
            rad.setColorAt(1.0, QColor(0, 0, 0, 0))
            rx = max(0.0, cx - corner_r)
            ry = max(0.0, cy - corner_r)
            rw = corner_r if cx == 0 or cx == w else corner_r * 2
            rh = corner_r if cy == 0 or cy == h else corner_r * 2
            painter.fillRect(QRectF(rx, ry, rw, rh), QBrush(rad))
            continue
        border_grad = QLinearGradient(0, 0, w, h)
        border_grad.setColorAt(0.0, c_pink)
        border_grad.setColorAt(0.33, c_lav)
        border_grad.setColorAt(0.66, c_blue)
        border_grad.setColorAt(1.0, c_cyan)
        pen = QPen(QBrush(border_grad), border_width)
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        inset = border_width / 2.0
        painter.drawRect(QRectF(inset, inset, w - 2 * inset, h - 2 * inset))


async def ws_listener_loop(overlay: DesktopEdgeGlowOverlay, port: int=8765, parent_pid: Optional[int]=None):
    '''Listens to assistant event emissions via WebSocket and updates glow state.'''

    import psutil
    uri = f'ws://127.0.0.1:{port}'
    log.info(f'Connecting to ws bridge at {uri}...')
    try:
        async with websockets.connect(uri, ping_interval=None) as ws:
            log.info('🌟 Desktop Edge Glow successfully connected to WebSocket bridge.')
            msg = await ws.recv()
            for line in msg.split('\n'):
                line = line.strip()
                if not line:
                    continue
                try:
                    try:
                        data = json.loads(line)
                        event_name = data.get('event') or data.get('name')
                        args = data.get('args') or []
                        if event_name == 'edgeGlowState' and args:
                            overlay.update_state(str(args[0]))
                        elif event_name == 'speakingState' and args:
                            is_speaking = bool(args[0])
                            if is_speaking:
                                overlay.update_state('assistant_speaking')
                            elif overlay.state in ('assistant_speaking', 'greeting', 'briefing'):
                                overlay.update_state('active')
                        elif event_name == 'wakeState' and args:
                            st = str(args[0]).lower().strip()
                            if st == 'standby':
                                overlay.update_state('standby')
                            elif st == 'active':
                                overlay.update_state('waking')
                        elif event_name == 'voiceState' and args:
                            vs = str(args[0]).upper().strip()
                            if vs == 'WAKE_WORD_DETECTED':
                                overlay.update_state('waking')
                            elif vs in ('GREETING', 'ASSISTANT_SPEAKING', 'AI_RESPONDING', 'BRIEFING', 'TTS_PLAYING'):
                                overlay.update_state('assistant_speaking')
                            elif vs == 'USER_SPEAKING':
                                overlay.update_state('user_speaking')
                            elif vs in ('PROCESSING', 'TOOL_EXECUTING', 'ASSISTANT_THINKING'):
                                overlay.update_state('thinking')
                            elif vs == 'LISTENING':
                                overlay.update_state('active')
                            elif vs in ('IDLE', 'STANDBY'):
                                overlay.update_state('standby')
                    except Exception:
                        pass
                finally:
                    pass
                continue
    except Exception:
        if parent_pid:
            try:
                if not psutil.pid_exists(parent_pid):
                    log.info('Parent process terminated. Exiting edge glow overlay...')
                    os._exit(0)
            except Exception:
                pass
        await asyncio.sleep(0.5)
    await asyncio.sleep(0.5)

def run_standalone_glow(port: int=8765, parent_pid: Optional[int]=None):
    '''Entry point when running as a standalone process.'''

    if not _HAVE_DEPS:
        log.error('PyQt5 / win32gui not available.')
        return
    app = QApplication(sys.argv)
    overlay = DesktopEdgeGlowOverlay()
    overlay.show()
    def _run_async():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(ws_listener_loop(overlay, port, parent_pid))

    threading.Thread(target=_run_async, daemon=True, name='GlowWSListener').start()
    log.info('🌟 Desktop Edge Glow overlay initialized in ambient standby mode.')
    sys.exit(app.exec_())

def launch_desktop_glow_process(port: int=8765):
    '''Spawns the Desktop Edge Glow overlay in its own independent process.'''

    import subprocess
    parent_pid = str(os.getpid())
    python_exe = sys.executable
    if getattr(sys, 'frozen', False):
        cmd = [python_exe, '--glow', str(port), parent_pid]
    else:
        script_path = os.path.abspath(__file__)
        cmd = [python_exe, script_path, str(port), parent_pid]
    creation_flags = 0
    if sys.platform == 'win32':
        creation_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 134217728)
    try:
        proc = subprocess.Popen(cmd, creationflags=creation_flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log.info(f'🚀 Launched Desktop Edge Glow subprocess (PID: {proc.pid})')
        return proc
    except Exception as e:
        log.warning(f'Could not launch Desktop Edge Glow process: {e}')

if __name__ == '__main__':
    port_arg = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8765
    pid_arg = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else None
    run_standalone_glow(port_arg, pid_arg)
# WARNING: Decompyle incomplete
