'''

Tools/volume.py - Windows System Volume Control

'''

import os
import subprocess
import logging
import re
log = logging.getLogger('MJ.volume')
TOOL_PREFIX = 'volume:'
IS_SILENT = True
TRIGGER_HINT = 'volume up, volume down, sound badhao, mute karo, volume 50% karo, system sound check karo'

def run_helper(action: str, value: float=0.0) -> str:
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        script_path = os.path.join(script_dir, 'volume_helper.ps1')
        cmd = ['powershell', '-ExecutionPolicy', 'Bypass', '-File', script_path, '-action', action]
        if action == 'set':
            cmd.extend(['-value', str(value)])
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        log.warning(f'Volume helper failed: {res.stderr}')
        return ''
    except Exception as e:
        log.warning(f'Error calling volume helper: {e}')
        return ''

def get_volume() -> int:
    out = run_helper('get')
    try:
        if out:
            return int(out)
        return -1
    except ValueError:
        return -1

def set_volume(level: int) -> str:
    level = max(0, min(100, level))
    run_helper('set', level)
    return f'Volume level {level}% set kar diya hai Boss.'

def run(command: str) -> str:
    command = command.strip().lower()
    if not command or command in ('get', 'status', 'check', 'show'):
        curr = get_volume()
        if curr != -1:
            return f'Abhi system volume {curr}% hai Boss.'
        return 'Volume check nahi kar payi Boss.'
    if any((k in command for k in ('up', 'increase', 'badhao', 'raise', 'tez', 'high'))):
        curr = get_volume()
        if curr == -1:
            curr = 50
        target = min(100, curr + 10)
        return set_volume(target)
    if any((k in command for k in ('down', 'decrease', 'kam', 'low', 'dheema', 'ghatao'))):
        curr = get_volume()
        if curr == -1:
            curr = 50
        target = max(0, curr - 10)
        return set_volume(target)
    if command in ('mute', 'unmute', 'toggle'):
        run_helper('mute')
        return 'Mute status toggle kar diya hai Boss.'
    nums = re.findall('\\d+', command)
    if nums:
        target = int(nums[0])
        return set_volume(target)
    return f"Volume command samajh nahi aaya: '{command}'."

