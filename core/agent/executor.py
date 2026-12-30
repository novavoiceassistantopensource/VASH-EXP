'''
core/agent/executor.py — Action execution engine routing structured actions through the multi-layer hierarchy.
'''

import time
import logging
from typing import (Optional, Dict, Any, Tuple)
from core.agent.schema import (Action, Target, TargetType)
from core.computer.controller import ComputerController, get_computer_controller
from core.perception.observer import ComputerObserver, get_computer_observer
log = logging.getLogger('Core.Agent.Executor')

class ActionExecutor:
    '''Executes validated Actions across Level 1 (Native OS) down to Level 5 (Mouse/Keyboard).'''

    ''
    ''
    def __init__(self, controller: Optional[ComputerController]=None, observer: Optional[ComputerObserver]=None):
        self.controller = controller or get_computer_controller()
        self.observer = observer or get_computer_observer()

    def execute(self, action: Action) -> Tuple[bool, str]:
        '''
        Executes a single action.
        Returns (success: bool, result_message: str).
        '''

        act_name = action.action.lower()
        params = action.params
        target = action.target
        log.info(f"⚡ [EXECUTOR] Executing '{act_name}' (Target: {target.name if target else 'None'}, Params: {params})")
        try:
            if act_name == 'open_app':
                app_name = params.get('app_name') or (target.name if target else '')
                success = self.controller.launch_app(app_name)
                if success:
                    self.controller.wait_for_app_startup(app_name, timeout=4.0)
                    self.observer.invalidate_cache()
                    return True, f'Launched application: {app_name}'
                self.observer.invalidate_cache()
                return False, f'Failed to launch application: {app_name}'
            if act_name == 'close_app':
                app_name = params.get('app_name') or (target.name if target else '')
                success = self.controller.terminate_app(app_name)
                self.observer.invalidate_cache()
                return success, f'Terminated {app_name}' if success else f'Could not terminate {app_name}'
            if act_name == 'focus_window':
                win_name = params.get('window_title') or (target.name if target else '')
                success = self.controller.focus_window(win_name)
                self.observer.invalidate_cache()
                return success, f'Focused window: {win_name}' if success else f'Window not found: {win_name}'
            if act_name == 'minimize_window':
                target_win = params.get('window_title') or (target.name if target else None)
                self.controller.minimize_window(target_win)
                self.observer.invalidate_cache()
                return (True, 'Window minimized.')
            if act_name == 'maximize_window':
                target_win = params.get('window_title') or (target.name if target else None)
                self.controller.maximize_window(target_win)
                self.observer.invalidate_cache()
                return (True, 'Window maximized.')
            if act_name == 'restore_window':
                target_win = params.get('window_title') or (target.name if target else None)
                self.controller.restore_window(target_win)
                self.observer.invalidate_cache()
                return (True, 'Window restored.')
            if act_name == 'close_window':
                target_win = params.get('window_title') or (target.name if target else None)
                self.controller.close_window(target_win)
                self.observer.invalidate_cache()
                return (True, 'Window closed.')
            if act_name in ('click', 'double_click', 'right_click'):
                cx, cy = None, None
                if target and target.x is not None and target.y is not None:
                    cx, cy = target.x, target.y
                elif 'x' in params and 'y' in params:
                    cx, cy = int(params['x']), int(params['y'])
                elif target and target.name:
                    loc = self.observer.locate_target(target.name)
                    if loc:
                        cx, cy = loc['x'], loc['y']
                        log.info(f"Target '{target.name}' resolved via {loc['source']} at ({cx}, {cy})")
                    else:
                        self.observer.invalidate_cache()
                        return False, f"Could not locate target '{target.name}' via UI Automation or Vision."
                button = params.get('button', 'left')
                if act_name == 'double_click':
                    self.controller.double_click(cx, cy)
                elif act_name == 'right_click':
                    self.controller.right_click(cx, cy)
                else:
                    self.controller.click(cx, cy, button=button)
                self.observer.invalidate_cache()
                return True, f'Clicked at ({cx}, {cy})' if cx is not None else 'Clicked at current position.'
            if act_name == 'move_mouse':
                x, y = int(params['x']), int(params['y'])
                self.controller.move_mouse(x, y)
                self.observer.invalidate_cache()
                return True, f'Moved mouse to ({x}, {y})'
            if act_name == 'scroll':
                clicks = int(params.get('clicks', -3))
                x = int(params['x']) if 'x' in params else None
                y = int(params['y']) if 'y' in params else None
                self.controller.scroll(clicks, x=x, y=y)
                self.observer.invalidate_cache()
                return True, f'Scrolled {clicks} clicks.'
            if act_name == 'type':
                text = params.get('text', '')
                use_clip = bool(params.get('use_clipboard', True))
                self.controller.type_text(text, use_clipboard=use_clip)
                self.observer.invalidate_cache()
                return True, f'Typed text: {text}'
            if act_name == 'press_key':
                key = params.get('key', 'enter')
                repeat = int(params.get('repeat', 1))
                self.controller.press_key(key, repeat=repeat)
                self.observer.invalidate_cache()
                return True, f"Pressed key '{key}' ({repeat} times)"
            if act_name == 'hotkey':
                keys = params.get('keys', '')
                if isinstance(keys, str):
                    key_list = [k.strip() for k in keys.split('+')]
                else:
                    key_list = list(keys)
                self.controller.hotkey(*key_list)
                self.observer.invalidate_cache()
                return True, f'Triggered hotkey: {keys}'
        except Exception as e:
            log.error(f'Executor exception in {act_name}: {e}', exc_info=True)
            try:
                return False, f'Execution failed: {e}'
            finally:
                self.observer.invalidate_cache()
        if act_name == 'wait':
            secs = float(params.get('seconds', 1.0))
            time.sleep(secs)
            self.observer.invalidate_cache()
            return True, f'Waited {secs}s'
        if act_name == 'screenshot':
            save_p = params.get('save_path') or f'screenshots/user_snap_{int(time.time())}.png'
            self.controller.screenshot(save_path=save_p)
            self.observer.invalidate_cache()
            return True, f'Screenshot saved to {save_p}'
        if act_name == 'create_folder':
            import pathlib
            p = pathlib.Path(params['folder_path']).expanduser().resolve()
            p.mkdir(parents=True, exist_ok=True)
            self.observer.invalidate_cache()
            return True, f'Folder created: {str(p)}'
        if act_name == 'create_file':
            import pathlib
            p = pathlib.Path(params['file_path']).expanduser().resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            content = params.get('content', '')
            p.write_text(content, encoding='utf-8')
            self.observer.invalidate_cache()
            return True, f'File created: {str(p)}'
        if act_name == 'delete_file':
            import send2trash
            p = params['path']
            send2trash.send2trash(p)
            self.observer.invalidate_cache()
            return True, f'File moved to Recycle Bin safely: {p}'
        if act_name == 'lock_system':
            import ctypes
            ctypes.windll.user32.LockWorkStation()
            self.observer.invalidate_cache()
            return (True, 'Workstation locked.')
        if act_name == 'open_url':
            import webbrowser
            url = params['url']
            webbrowser.open(url)
            self.observer.invalidate_cache()
            return True, f'Opened URL: {url}'
        self.observer.invalidate_cache()
        return False, f"Action '{act_name}' not implemented in executor."


