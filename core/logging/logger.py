'''
core/logging/logger.py — Structured multi-target logger with startup metrics and activity file logging.
'''

import os
import sys
import time
import logging
from typing import Optional, Dict
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

class StartupMetrics:
    _start_time = time.perf_counter()
    _timestamps: Dict[str, float] = {}
    @classmethod
    def mark(cls, stage_name: str, details: str=''):
        now = time.perf_counter()
        elapsed_ms = (now - cls._start_time) * 1000.0
        cls._timestamps[stage_name] = elapsed_ms
        msg = f'⏱️ [STARTUP] {stage_name:<24} +{elapsed_ms:7.1f} ms'
        if details:
            msg += f' | {details}'
        logging.getLogger('Startup').info(msg)

    @classmethod
    def get_summary(cls) -> Dict[str, float]:
        return cls._timestamps


def configure_logging(level: int=logging.INFO, log_file: Optional[str]=None):
    '''Configures root logger with clean formatting and optional file handler.'''

    formatter = logging.Formatter(fmt='%(asctime)s [%(levelname)s] [%(name)s] %(message)s', datefmt='%H:%M:%S')
    root = logging.getLogger()
    root.setLevel(level)
    if not root.handlers:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(formatter)
        root.addHandler(console)
    if log_file:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
            file_handler = logging.FileHandler(log_file, encoding='utf-8')
            file_handler.setFormatter(formatter)
            root.addHandler(file_handler)
            return
        except Exception:
            pass

def log_activity(activity_type: str, details: str, activity_log_path: str='activity_log.txt'):
    """Appends high-level interaction activity to the assistant's activity log."""

    try:
        ts = time.strftime('%Y-%m-%d %H:%M:%S')
        entry = f'[{ts}] [{activity_type}] {details}\n'
        with open(activity_log_path, 'a', encoding='utf-8') as f:
            f.write(entry)
    except Exception:
        return

