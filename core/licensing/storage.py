'''
core/licensing/storage.py — Secure Storage and Hardware Identity for Universal Licensing.
'''

import os
import logging
import hashlib
import uuid
from typing import (Dict, Optional, List, Tuple)
from core.licensing.models import ProductType
log = logging.getLogger('Core.Licensing.Storage')

def sanitize_key(key: Optional[str]) -> str:
    '''Returns a redacted version of an access key for safe logging.'''

    if not key:
        return '<EMPTY>'
    k = key.strip()
    if len(k) <= 6:
        return '***'
    return f'{k[:3]}...{k[-3:]}'

def get_registry_env(key_name: str) -> str:
    '''Read environment variable directly from Windows User (HKCU) or System (HKLM) Registry.'''

    try:
        import winreg
    except Exception:
        return ''
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, key_name)
        winreg.CloseKey(key)
        if val and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    try:
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment', 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
            val, _ = winreg.QueryValueEx(key, key_name)
            winreg.CloseKey(key)
            if val and str(val).strip():
                return str(val).strip()
        except Exception:
            pass
    except Exception:
        return ''
    try:
        if os.environ.get('UNITTEST_MODE') == '1':
            return os.environ.get(key_name, '').strip()
    except Exception:
        pass
    return ''

def set_registry_env(key_name: str, value: str) -> bool:
    '''Write environment variable directly to HKCU\\Environment (guarded against test keys).'''

    val_upper = str(value).strip().upper()
    if os.environ.get('UNITTEST_MODE') == '1' or 'TEST' in val_upper or '9999' in val_upper:
        os.environ[key_name] = str(value).strip()
        return True
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_WRITE)
        winreg.SetValueEx(key, key_name, 0, winreg.REG_SZ, str(value).strip())
        winreg.CloseKey(key)
        os.environ[key_name] = str(value).strip()
        return True
    except Exception as e:
        log.warning(f'Could not persist {key_name} to Windows registry: {e}')
        os.environ[key_name] = str(value).strip()
        return False

def get_machine_guid() -> str:
    '''Read stable Windows MachineGuid from registry or hardware MAC hash.'''

    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\Microsoft\\Cryptography', 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        guid, _ = winreg.QueryValueEx(key, 'MachineGuid')
        winreg.CloseKey(key)
        if guid and str(guid).strip():
            return str(guid).strip()
    except Exception:
        pass
    mac = uuid.getnode()
    return hashlib.sha256(f'STATIC_HW_{mac}'.encode()).hexdigest()[:36]

def discover_stored_keys() -> List[Tuple[ProductType, str]]:
    '''
    Scans Windows system/user registry environment variables for product access keys.
    Authoritatively prioritizes system & user registry over local folder files.
    '''

    discovered = []
    for prod in ProductType.MJ, ProductType.NOVA, ProductType.ELEVEN:
        prefix = prod.value.upper()
        key = get_registry_env(f'{prefix}_ACCESS_KEY')
        if key:
            discovered.append((prod, key))
    generic_key = get_registry_env('ACCESS_KEY')
    if generic_key:
        if not any((k == generic_key for _, k in discovered)):
            discovered.append((ProductType.UNKNOWN, generic_key))
    return discovered

def save_license_info(product: ProductType, access_key: str, tier: str='elite') -> None:
    '''Persists validated license information to environment and registry.'''

    prefix = product.value.upper()
    set_registry_env(f'{prefix}_ACCESS_KEY', access_key)
    set_registry_env(f'{prefix}_IS_ACTIVATED', '1')
    set_registry_env(f'{prefix}_VARIANT', tier)
    set_registry_env(f'{prefix}_TIER', tier)
    set_registry_env('ACCESS_KEY', access_key)
    set_registry_env('IS_ACTIVATED', '1')
    set_registry_env('ACTIVE_PRODUCT', product.value)
    log.info(f'✅ Saved license for [{prefix}] (Key: {sanitize_key(access_key)}, Tier: {tier})')

