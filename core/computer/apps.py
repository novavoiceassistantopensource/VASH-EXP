'''
core/computer/apps.py — Windows application detection, launcher, process lifecycle, and startup synchronization.
'''

import os
import time
import logging
import subprocess
import psutil
from typing import (Dict, List, Optional, Any)
from pathlib import Path
from core.tools.common.app_open import (APP_ALIASES, _find_in_app_paths, _find_in_start_menu, _find_common_locations)
log = logging.getLogger('Core.Computer.Apps')

class AppController:
    '''Manages application discovery, launching, process inspection, and termination.'''

    def detect_installed_applications(self) -> List[str]:
        '''Returns list of installed/recognized application names.'''

        known = set(APP_ALIASES.keys())
        start_dirs = [Path(os.environ.get('ProgramData', 'C:/ProgramData')) / 'Microsoft/Windows/Start Menu/Programs', Path(os.path.expanduser('~')) / 'AppData/Roaming/Microsoft/Windows/Start Menu/Programs']
        for s_dir in start_dirs:
            if s_dir.exists():
                try:
                    for lnk in s_dir.rglob('*.lnk'):
                        known.add(lnk.stem.lower())
                except Exception:
                    continue
        return sorted(list(known))

    def detect_running_application(self, app_name: str) -> Optional[int]:
        '''Returns PID of matching running application if active, else None.'''

        q = app_name.strip().lower()
        if q in APP_ALIASES:
            mode, target = APP_ALIASES[q]
            if mode == 'cmd':
                q = target.lower()
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                name = proc.info['name'].lower()
                if q in name or name.startswith(q):
                    return proc.info['pid']
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

    def launch_application(self, app_name: str, args: Optional[List[str]]=None) -> bool:
        '''Launches application via alias, registry path, Start Menu shortcut, or system command.'''

        clean_name = app_name.strip().lower()
        log.info(f'Launching application: {clean_name}')
        if clean_name in APP_ALIASES:
            mode, target = APP_ALIASES[clean_name]
            try:
                if mode == 'protocol':
                    os.startfile(target)
                    return True
                if mode == 'cmd':
                    cmd = [target] + (args or [])
                    subprocess.Popen(cmd, shell=True)
                    return True
            except Exception as e:
                log.warning(f'Alias launch failed for {clean_name}: {e}')
        reg_path = _find_in_app_paths(clean_name)
        if reg_path:
            try:
                cmd = [reg_path] + (args or [])
                subprocess.Popen(cmd)
            except Exception as e:
                log.warning(f'Registry launch failed for {clean_name}: {e}')
            return True
        lnk_path = _find_in_start_menu(clean_name)
        if lnk_path:
            try:
                os.startfile(lnk_path)
            except Exception as e:
                log.warning(f'Start Menu launch failed for {clean_name}: {e}')
            return True
        try:
            cmd = [clean_name] + (args or [])
            subprocess.Popen(cmd, shell=True)
        except Exception as e:
            log.error(f'Fallback launch failed for {clean_name}: {e}')
            return False
        return True

    def wait_for_application_startup(self, app_name: str, timeout: float=6.0) -> bool:
        '''Waits for an application process to start and register a window.'''

        start = time.time()
        while time.time() - start < timeout:
            pid = self.detect_running_application(app_name)
            if pid:
                time.sleep(0.5)
                return True
            time.sleep(0.3)
        return False

    def terminate_application(self, app_name: str, force: bool=False) -> bool:
        '''Terminates matching process.'''

        q = app_name.strip().lower()
        if q in APP_ALIASES:
            mode, target = APP_ALIASES[q]
            if mode == 'cmd':
                q = target.lower()
        found = False
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                name = proc.info['name'].lower()
                if q in name or name.startswith(q):
                    if force:
                        proc.kill()
                    else:
                        proc.terminate()
                    found = True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return found


