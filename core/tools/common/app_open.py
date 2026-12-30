'''
core/tools/common/app_open.py — Direct & Robust Windows Application Launcher for MJ & Platform Assistants.
Resolves applications via direct executable paths, Windows protocol handlers, registry App Paths, and Start Menu shortcuts
without relying on flaky GUI keypresses.
'''

import os
import sys
import time
import shutil
import logging
import subprocess
from pathlib import Path
from typing import Optional, Tuple
log = logging.getLogger('Core.Tools.AppOpen')
TOOL_PREFIX = 'open_app:'
IS_SILENT = True
TRIGGER_HINT = 'chrome kholo, notepad open karo, spotify open karo, vs code open'
APP_ALIASES = {'code': ('cmd', 'code'), 'vscode': ('cmd', 'code'), 'vs code': ('cmd', 'code'), 'visual studio code': ('cmd', 'code'), 'visual studio': ('cmd', 'devenv'), 'pycharm': ('cmd', 'pycharm'), 'sublime': ('cmd', 'subl'), 'git bash': ('cmd', 'git-bash'), 'chrome': ('cmd', 'chrome'), 'google chrome': ('cmd', 'chrome'), 'edge': ('cmd', 'msedge'), 'msedge': ('cmd', 'msedge'), 'microsoft edge': ('cmd', 'msedge'), 'brave': ('cmd', 'brave'), 'firefox': ('cmd', 'firefox'), 'spotify': ('protocol', 'spotify:'), 'whatsapp': ('protocol', 'whatsapp:'), 'discord': ('protocol', 'discord:'), 'telegram': ('protocol', 'tg:'), 'vlc': ('cmd', 'vlc'), 'notepad': ('cmd', 'notepad'), 'calc': ('cmd', 'calc'), 'calculator': ('cmd', 'calc'), 'cmd': ('cmd', 'cmd'), 'terminal': ('cmd', 'wt'), 'windows terminal': ('cmd', 'wt'), 'powershell': ('cmd', 'powershell'), 'taskmgr': ('cmd', 'taskmgr'), 'task manager': ('cmd', 'taskmgr'), 'explorer': ('cmd', 'explorer'), 'file explorer': ('cmd', 'explorer'), 'control panel': ('cmd', 'control'), 'settings': ('protocol', 'ms-settings:'), 'paint': ('cmd', 'mspaint'), 'snipping tool': ('cmd', 'snippingtool'), 'word': ('cmd', 'winword'), 'excel': ('cmd', 'excel'), 'powerpoint': ('cmd', 'powerpnt')}

def _find_in_app_paths(app_name: str) -> Optional[str]:
    '''Checks Windows Registry App Paths for registered applications.'''

    try:
        import winreg
        for root_key in winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE:
            for suffix in ('', '.exe'):
                try:
                    try:
                        sub_key = f'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{app_name}{suffix}'
                        with winreg.OpenKey(root_key, sub_key) as key:
                            val, _ = winreg.QueryValueEx(key, '')
                            if val and os.path.exists(val):
                                return val
                    except Exception:
                        continue
                except Exception:
                    return
                try:
                    try:
                        pass
                    except Exception:
                        continue
                except Exception:
                    return
    except Exception:
        return

def _find_in_start_menu(app_name: str) -> Optional[str]:
    '''Scans Start Menu folders for matching .lnk shortcuts.'''

    start_dirs = [Path(os.environ.get('ProgramData', 'C:/ProgramData')) / 'Microsoft/Windows/Start Menu/Programs', Path(os.path.expanduser('~')) / 'AppData/Roaming/Microsoft/Windows/Start Menu/Programs']
    query = app_name.lower().replace(' ', '').replace('-', '')
    for s_dir in start_dirs:
        if s_dir.exists():
            try:
                for lnk in s_dir.rglob('*.lnk'):
                    stem_clean = lnk.stem.lower().replace(' ', '').replace('-', '')
                    if query == stem_clean or query in stem_clean:
                        if stem_clean.startswith('uninstall'):
                            continue
                    return str(lnk)
            except Exception:
                continue
            try:
                pass
            except Exception:
                continue

def _find_common_locations(app_name: str) -> Optional[str]:
    '''Checks common local app locations (e.g. VS Code, Chrome, Spotify).'''

    user_local = os.environ.get('LOCALAPPDATA', '')
    prog_files = os.environ.get('ProgramFiles', 'C:\\Program Files')
    prog_files_x86 = os.environ.get('ProgramFiles(x86)', 'C:\\Program Files (x86)')
    lookup = {'code': [f'{user_local}\\Programs\\Microsoft VS Code\\Code.exe', f'{prog_files}\\Microsoft VS Code\\Code.exe', f'{prog_files_x86}\\Microsoft VS Code\\Code.exe'], 'chrome': [f'{prog_files}\\Google\\Chrome\\Application\\chrome.exe', f'{prog_files_x86}\\Google\\Chrome\\Application\\chrome.exe', f'{user_local}\\Google\\Chrome\\Application\\chrome.exe'], 'spotify': [f'{user_local}\\Spotify\\Spotify.exe', f'{prog_files}\\Spotify\\Spotify.exe'], 'brave': [f'{prog_files}\\BraveSoftware\\Brave-Browser\\Application\\brave.exe', f'{user_local}\\BraveSoftware\\Brave-Browser\\Application\\brave.exe']}
    q = app_name.lower()
    for key, paths in lookup.items():
        if q == key or key in q:
            for p in paths:
                if not os.path.exists(p):
                    continue
                return p

def launch_application_direct(app_name: str) -> Tuple[bool, str]:
    '''
    Launches an application with deterministic priority:
    1. Protocol handler (e.g., spotify:, whatsapp:, ms-settings:)
    2. PATH binary (e.g., code.CMD, notepad.exe, chrome.exe)
    3. Registry App Paths
    4. Known disk locations
    5. Start Menu shortcut (.lnk)
    6. System start command fallback
    '''

    clean_name = app_name.strip()
    key = clean_name.lower()
    mapped_type, target = APP_ALIASES.get(key, ('cmd', clean_name))
    if mapped_type == 'protocol' or target.endswith(':'):
        try:
            os.system(f'start "" "{target}"')
            log.info(f'⚡ [AppLauncher] Protocol launched: {target}')
            return
        except Exception as e:
            log.warning(f'Protocol launch failed for {target}: {e}')
    for cand in target, f'{target}.exe', f'{target}.cmd', f'{target}.bat':
        bin_path = shutil.which(cand)
        if bin_path:
            try:
                subprocess.Popen(f'start "" "{bin_path}"', shell=True)
                log.info(f'⚡ [AppLauncher] Launched via PATH: {bin_path}')
            except Exception as e:
                log.warning(f'Failed to spawn {bin_path}: {e}')
                continue
            return True, f"'{clean_name}' open kar diya Boss"
    reg_path = _find_in_app_paths(target) or _find_in_app_paths(clean_name)
    if reg_path:
        try:
            os.startfile(reg_path)
            log.info(f'⚡ [AppLauncher] Launched via Registry: {reg_path}')
            return
        except Exception as e:
            log.warning(f'Failed to startfile {reg_path}: {e}')
    known_path = _find_common_locations(target) or _find_common_locations(clean_name)
    if known_path:
        try:
            os.startfile(known_path)
            log.info(f'⚡ [AppLauncher] Launched via Common Paths: {known_path}')
            return
        except Exception as e:
            log.warning(f'Failed to startfile {known_path}: {e}')
    lnk_path = _find_in_start_menu(target) or _find_in_start_menu(clean_name)
    if lnk_path:
        try:
            os.startfile(lnk_path)
            log.info(f'⚡ [AppLauncher] Launched via Start Menu Shortcut: {lnk_path}')
            return
        except Exception as e:
            log.warning(f'Failed to startfile {lnk_path}: {e}')
    try:
        subprocess.Popen(f'start "" "{clean_name}"', shell=True)
        log.info(f'⚡ [AppLauncher] Executed fallback start command: {clean_name}')
    except Exception as e:
        log.error(f"All launch attempts failed for '{clean_name}': {e}")
        return False, f'App nahi khula Boss: {e}'
    return True, f"'{clean_name}' open kar diya Boss"

def run(app_name: str) -> str:
    '''Entry point for Voice Assistant ToolRunner and Automation Engine.'''

    app_name = app_name.strip()
    if not app_name:
        return 'Kaun sa app kholun Boss?'
    success, msg = launch_application_direct(app_name)
    return msg

