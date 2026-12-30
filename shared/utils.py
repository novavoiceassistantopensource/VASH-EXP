"""
shared/utils.py — Common helper utilities for file operations, system queries, and JSON manipulation.
"""

import os
import sys
import json
import time
import socket
import pathlib
import tempfile
import logging
from typing import Any, Optional, Dict, List

log = logging.getLogger("Shared.Utils")

def find_free_port(start_port: int = 8765, max_attempts: int = 50) -> int:
    """Find an available TCP port starting from start_port."""
    for port in range(start_port, start_port + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start_port

def safe_json_read(file_path: pathlib.Path, default: Any = None) -> Any:
    """Safely read and parse a JSON file with retries for Windows file-lock resilience."""
    if default is None:
        default = {}
    if not file_path.exists() or file_path.stat().st_size == 0:
        return default
    for _ in range(5):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
        except Exception as e:
            log.debug(f"safe_json_read failed on {file_path}: {e}")
            break
    return default

def safe_json_write(file_path: pathlib.Path, data: Any, indent: int = 2) -> bool:
    """Atomic and thread-safe JSON file writer using temporary file swap."""
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=file_path.parent, delete=False, encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            tmp_name = f.name
        os.replace(tmp_name, str(file_path))
        return True
    except Exception as e:
        log.error(f"safe_json_write failed on {file_path}: {e}")
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=indent)
            return True
        except Exception as fallback_e:
            log.error(f"Fallback write also failed on {file_path}: {fallback_e}")
            return False
