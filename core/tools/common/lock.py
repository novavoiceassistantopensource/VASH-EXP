'''

Tools/lock.py - Lock Windows PC Workstation for MJ/Nova

'''

import ctypes
import logging
log = logging.getLogger('MJ.lock')
TOOL_NAME = 'lock_pc'
TOOL_PREFIX = 'lock:'
IS_SILENT = True
TRIGGER_HINT = 'lock karo, PC lock, screen band karo'

def lock_workstation() -> str:
    try:
        ctypes.windll.user32.LockWorkStation()
        return 'PC lock kar diya hai Boss'
    except Exception as e:
        return f'Lock error: {e}'

def run(query: str='') -> str:
    return lock_workstation()

