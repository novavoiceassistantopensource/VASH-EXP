'''
core/ui/base_window.py — Unified PyQt5 WebEngine Window & Edge/Chrome App Launcher.
'''

import sys
import os
import json
import socket
import logging
import pathlib
import threading
import subprocess
from typing import Optional, Tuple
log = logging.getLogger('Core.UI.Window')
os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--ignore-gpu-blocklist --enable-features=CSSBackdropFilter,BackdropFilter --unsafely-treat-insecure-origin-as-secure=file:// --use-fake-ui-for-media-stream --autoplay-policy=no-user-gesture-required --no-user-gesture-required --log-level=3'
try:
    from PyQt5.QtCore import (QUrl, QSize, Qt, QCoreApplication)
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    from PyQt5.QtGui import QIcon, QColor
    from PyQt5.QtWidgets import QApplication, QMainWindow
    from PyQt5.QtWebEngineWidgets import (QWebEngineView, QWebEnginePage, QWebEngineSettings)
    _HAVE_PYQT = True
    class CustomWebEnginePage(QWebEnginePage):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.featurePermissionRequested.connect(self._on_feature_permission)

        def _on_feature_permission(self, url, feature):
            if feature == QWebEnginePage.MediaAudioCapture:
                self.setFeaturePermission(url, feature, QWebEnginePage.PermissionGrantedByUser)

        def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
            pass


    class BaseAssistantWindow(QMainWindow):
        def __init__(self, url: str, title: str='Voice Assistant', width: int=1280, height: int=768, icon_path: Optional[str]=None):
            super().__init__()
            self.setWindowTitle(title)
            self.setMinimumSize(QSize(1024, 600))
            self.resize(width, height)
            self.setStyleSheet('background-color: #0b0f19;')
            if icon_path and os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
            try:
                screen = QApplication.primaryScreen().availableGeometry()
                x = screen.x() + (screen.width() - width) // 2
                y = screen.y() + (screen.height() - height) // 2
                if x >= 0 and y >= 0:
                    self.move(x, y)
            except Exception:
                pass
            self.setWindowState(Qt.WindowMaximized)
            self.browser = QWebEngineView()
            self.browser.setStyleSheet('background-color: #0b0f19;')
            try:
                from PyQt5.QtWebEngineWidgets import QWebEngineProfile
                _profile_dir = str(pathlib.Path(os.environ.get('LOCALAPPDATA', os.path.expanduser('~'))) / 'MJ_E2' / 'webprofile')
                self._web_profile = QWebEngineProfile('MJAssistant', self.browser)
                self._web_profile.setPersistentStoragePath(_profile_dir)
                self._web_profile.setCachePath(_profile_dir + '_cache')
                self._web_profile.setPersistentCookiesPolicy(QWebEngineProfile.AllowPersistentCookies)
                self.page = CustomWebEnginePage(self._web_profile, self.browser)
            except Exception:
                self.page = CustomWebEnginePage(self.browser)
            settings = self.browser.settings()
            settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
            settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
            settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
            settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebGLEnabled, True)
            settings.setAttribute(QWebEngineSettings.Accelerated2dCanvasEnabled, True)
            if hasattr(QWebEngineSettings, 'PlaybackRequiresUserGesture'):
                settings.setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)
            self.page.setBackgroundColor(QColor('#0b0f19'))
            self.browser.setPage(self.page)
            self.browser.titleChanged.connect((lambda t: None))
            self.setCentralWidget(self.browser)
            self.browser.setUrl(QUrl(url))

        def navigate_to(self, url: str, title: Optional[str]=None):
            if title:
                self.setWindowTitle(title)
            self.browser.setUrl(QUrl(url))

        def closeEvent(self, event):
            log.info('PyQt window closed by user. Terminating application...')
            event.accept()
            os._exit(0)


except ImportError:
    _HAVE_PYQT = False
    BaseAssistantWindow = None

def launch_browser_fallback(url: str, title: str='Voice Assistant', width: int=1280, height: int=768):
    '''Fallback launcher using Microsoft Edge or Google Chrome app mode.'''

    log.info(f'Launching external browser window for {url}')
    edge_paths = [os.path.expandvars('%ProgramFiles(x86)%\\Microsoft\\Edge\\Application\\msedge.exe'), os.path.expandvars('%ProgramFiles%\\Microsoft\\Edge\\Application\\msedge.exe'), 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', 'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe']
    chrome_paths = [os.path.expandvars('%ProgramFiles%\\Google\\Chrome\\Application\\chrome.exe'), os.path.expandvars('%ProgramFiles(x86)%\\Google\\Chrome\\Application\\chrome.exe'), os.path.expandvars('%LocalAppData%\\Google\\Chrome\\Application\\chrome.exe')]
    for exe in edge_paths + chrome_paths:
        if not os.path.exists(exe):
            continue
        cmd = [exe, f'--app={url}', '--start-maximized', '--autoplay-policy=no-user-gesture-required', '--disable-features=Translate']
        try:
            subprocess.Popen(cmd)
        except Exception as e:
            log.error(f'Failed launching browser {exe}: {e}')
            continue
        return True
    import webbrowser
    webbrowser.open(url)
    return True

