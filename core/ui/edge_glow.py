'''
core/ui/edge_glow.py — Standalone full-screen desktop border glow overlay.
Translucent, click-through, animated border glow reflecting assistant voice states.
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
    _HAVE_QT = True
except ImportError:
    _HAVE_QT = False
log = logging.getLogger('Core.UI.EdgeGlow')
if _HAVE_QT:
    class DesktopEdgeGlowOverlay(QWidget):
        def __init__(self):
            super().__init__()
            self.state = 'standby'
            self.master_alpha = 0.0
            self.target_alpha = 0.0
            self.pulse_phase = 0.0
            self.last_update = time.time()
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.Tool)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            try:
                screen = QApplication.primaryScreen().geometry()
                self.setGeometry(screen)
            except Exception:
                self.resize(1920, 1080)
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._animate_tick)
            self.timer.start(16)

        def set_state(self, new_state: str):
            self.state = str(new_state).lower()
            if self.state in ('standby', 'idle'):
                self.target_alpha = 0.0
                return
            if self.state == 'waking':
                self.target_alpha = 0.8
                return
            if self.state in ('user_speaking', 'active'):
                self.target_alpha = 0.9
                return
            if self.state == 'thinking':
                self.target_alpha = 0.7
                return
            if self.state == 'assistant_speaking':
                self.target_alpha = 0.85

        def _animate_tick(self):
            dt = time.time() - self.last_update
            self.last_update = time.time()
            self.master_alpha += (self.target_alpha - self.master_alpha) * min(1.0, dt * 6.0)
            self.pulse_phase += dt * 3.0
            if self.master_alpha > 0.01:
                self.update()

        def paintEvent(self, event):
            if self.master_alpha <= 0.01:
                return
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            w, h = self.width(), self.height()
            alpha_int = int(self.master_alpha * 220)
            if self.state == 'user_speaking':
                color = QColor(0, 230, 150, alpha_int)
            elif self.state == 'thinking':
                color = QColor(160, 80, 255, alpha_int)
            elif self.state == 'assistant_speaking':
                color = QColor(0, 180, 255, alpha_int)
            else:
                color = QColor(0, 200, 255, int(alpha_int * 0.7))
            pen = QPen(color, 6.0)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(3, 3, w - 6, h - 6))


else:
    class DesktopEdgeGlowOverlay:
        def __init__(self):
            log.info('DesktopEdgeGlowOverlay stub (PyQt5 not installed).')

        def set_state(self, new_state: str):
            pass

        def show(self):
            pass

        def hide(self):
            pass


