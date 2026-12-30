'''
core/security/activation.py — Firebase Activation Client for Voice Assistant Products (MJ, NOVA, ELEVEN).
'''

import os
import threading
import logging

from core.licensing.models import ProductType
from core.licensing.storage import get_machine_guid, get_registry_env
from core.licensing.validator import LicenseValidator

log = logging.getLogger('Core.Security.Activation')


def is_activated_locally(env_prefix: str = 'MJ') -> bool:
    '''Checks if the product has a valid activation flag in environment or registry.'''
    prefix = env_prefix.upper()
    direct = get_registry_env(f'{prefix}_IS_ACTIVATED')
    if direct == '0':
        return False
    if direct == '1':
        key = get_registry_env(f'{prefix}_ACCESS_KEY') or os.environ.get(f'{prefix}_ACCESS_KEY', '')
        return bool(key and len(key.strip()) >= 6)
    if os.environ.get('UNITTEST_MODE') == '1':
        return os.environ.get(f'{prefix}_IS_ACTIVATED') == '1'
    return False


def _get_local_status(env_prefix: str = 'MJ') -> tuple[str, bool]:
    '''Returns (access_key, is_activated) for the specified product prefix.'''
    prefix = env_prefix.upper()
    key = get_registry_env(f'{prefix}_ACCESS_KEY') or os.environ.get(f'{prefix}_ACCESS_KEY', '')
    is_act = is_activated_locally(prefix)
    return key, is_act


def get_or_create_system_const_32() -> str:
    '''Returns stable machine identifier.'''
    return get_machine_guid()


def activate_key(access_key: str, env_prefix: str = 'MJ') -> tuple[bool, str, str]:
    '''
    Verifies and activates an access key against Firebase Realtime Database.
    Returns (success: bool, message: str, variant: str).
    '''
    key = (access_key or '').strip()
    prefix = (env_prefix or 'MJ').strip().upper()
    if not key:
        return False, 'Access key cannot be empty.', ''

    prod_enum = ProductType.from_str(prefix)
    res = LicenseValidator.validate_key(key, hint_product=prod_enum, force_refresh=True)
    if res.valid:
        variant = res.tier.value
        from core.config.env_manager import save_to_windows_env
        save_to_windows_env({
            f'{prefix}_IS_ACTIVATED': '1',
            f'{prefix}_ACCESS_KEY': key,
            f'{prefix}_VARIANT': variant,
            f'{prefix}_TIER': variant,
            'IS_ACTIVATED': '1',
            'ACCESS_KEY': key,
            'VARIANT': variant,
        })
        return True, res.message, variant

    from core.config.env_manager import save_to_windows_env
    save_to_windows_env({f'{prefix}_IS_ACTIVATED': '0'})
    return False, res.message, ''


def check_service_status(access_key: str, env_prefix: str = 'MJ') -> dict:
    '''Authoritatively validates license status against LicenseValidator.'''
    res = LicenseValidator.validate_key(access_key, hint_product=ProductType.from_str(env_prefix))
    return {
        'allowed': res.valid,
        'status': res.status.value,
        'message': res.message,
        'variant': res.tier.value,
        'tier': res.tier.value,
    }


def check_service_status_async(access_key: str, env_prefix: str = 'MJ', callback=None):
    '''Background asynchronous license status check.'''
    def _worker():
        res = check_service_status(access_key, env_prefix)
        if callback:
            try:
                callback(res)
            except Exception:
                pass

    t = threading.Thread(target=_worker, daemon=True, name=f'LicenseCheck-{env_prefix}')
    t.start()
