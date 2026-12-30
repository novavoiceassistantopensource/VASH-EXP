'''

Tools/brightness.py - Display Brightness Manager for MJ using WMI

'''

import subprocess
import logging
import re
log = logging.getLogger('MJ.brightness')
TOOL_PREFIX = 'brightness:'
IS_SILENT = True
TRIGGER_HINT = 'brightness badhao, display brightness 80% karo, screen low karo'

def get_brightness() -> int:
    '''Get the current screen brightness using native PowerShell WMI query.'''

    try:
        cmd = ['powershell', '-Command', '(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness']
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            out = res.stdout.strip()
            lines = [line.strip() for line in out.splitlines() if line.strip()]
            if lines:
                return int(lines[0])
    except Exception as e:
        log.warning(f'Error querying monitor brightness via PowerShell: {e}')
    return -1

def set_brightness(level: int) -> str:
    '''Set screen brightness level (0-100) using native PowerShell WMI call.'''

    try:
        level = max(0, min(100, level))
        cmd = ['powershell', '-Command', f'(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(0, {level})']
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            log.info(f'Screen brightness set to {level}% via PowerShell WMI.')
            return f'Brightness level {level}% set kar diya hai Boss.'
    except Exception as e:
        log.error(f'Failed to set screen brightness via PowerShell WMI: {e}', exc_info=True)
        return f'Brightness set karne me issue aaya Boss: {e}'
    return 'WMI Brightness control is system par supported nahi lag raha hai Boss (laptop screen hona zaroori hai).'

def run(query: str='') -> str:
    query = query.strip().lower()
    if not query:
        curr = get_brightness()
        if curr != -1:
            return f'Abhi screen brightness {curr}% hai Boss.'
        return 'Monitor standard brightness settings support nahi kar raha hai Boss.'
    if any((k in query for k in ('up', 'increase', 'badhao', 'raise', 'tez', 'high'))):
        curr = get_brightness()
        if curr == -1:
            curr = 50
        target = min(100, curr + 20)
        return set_brightness(target)
    if any((k in query for k in ('down', 'decrease', 'kam', 'low', 'dheema', 'ghatao'))):
        curr = get_brightness()
        if curr == -1:
            curr = 50
        target = max(0, curr - 20)
        return set_brightness(target)
    nums = re.findall('\\d+', query)
    if nums:
        target = int(nums[0])
        return set_brightness(target)
    return f"Brightness query samajh nahi aayi: '{query}'."

