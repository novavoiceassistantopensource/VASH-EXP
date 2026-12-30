'''
Tools/power.py - Unified PC Power Manager for MJ (Sleep, Hibernate, Restart, Shutdown, Lock, Unlock)
'''

import os
import ctypes
import logging
log = logging.getLogger('MJ.power')
TOOL_PREFIX = 'power:'
IS_SILENT = False
TRIGGER_HINT = 'pc shut down karo, computer sleep mode me daalo, restart system, lock pc, abort shutdown'

def run(command: str) -> str:
    command = command.strip().lower()
    try:
        if command == 'lock':
            ctypes.windll.user32.LockWorkStation()
            return 'PC ko lock kar diya hai Boss.'
        if command in ('unlock', 'unlock_pc'):
            from core.tools.common import unlock
            return unlock.unlock_workstation()
        if command == 'sleep':
            success = ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
            if success:
                return 'PC ko sleep mode me daal diya hai Boss.'
            return 'PC ko sleep mode me daalne me issue aaya.'
        if command == 'hibernate':
            success = ctypes.windll.powrprof.SetSuspendState(1, 1, 0)
            if success:
                return 'PC ko hibernate kar diya hai Boss.'
            return 'PC ko hibernate karne me issue aaya.'
        if command == 'shutdown':
            os.system('shutdown /s /t 10')
            return "Boss, PC 10 seconds me shut down hone wala hai. Agar abort karna ho, toh 'shutdown cancel karo' boliye."
        if command == 'restart':
            os.system('shutdown /r /t 10')
            return "Boss, PC 10 seconds me restart hone wala hai. Agar abort karna ho, toh 'restart cancel karo' boliye."
        if command in ('cancel', 'abort'):
            res = os.system('shutdown /a')
            if res == 0:
                return 'Scheduled power action successfully cancel/abort kar diya hai Boss.'
            return 'Koi scheduled power action active nahi mila, ya cancel karne me error aayi Boss.'
        return f"Unknown power command: '{command}'. Try 'lock', 'sleep', 'hibernate', 'shutdown', 'restart', or 'cancel'."
    except Exception as e:
        log.error(f"Power command '{command}' failed: {e}", exc_info=True)
        return f'Power command fail ho gaya Boss: {e}'

