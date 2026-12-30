'''
core/config/env_manager.py — Windows User Registry, .env parsing, and dynamic environment sync.
'''

import os
import sys
import pathlib
import logging
from typing import (Optional, Dict, Any)
log = logging.getLogger('Core.Config.Env')

def load_dotenv(dotenv_path: Optional[pathlib.Path]=None):
    '''Zero-dependency .env file parser.'''

    if dotenv_path is None:
        return
    if not dotenv_path.exists():
        return
    try:
        with open(dotenv_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    if line.startswith('#') or '=' not in line:
                        continue
                    k, v = line.split('=', 1)
                    k = k.strip()
                    v = v.strip().strip("'").strip('"')
                    if not k:
                        continue
                    if k in os.environ:
                        continue
                    os.environ[k] = v
    except Exception as e:
        log.debug(f'Error loading .env from {dotenv_path}: {e}')

def sync_registry_to_env(agent_name: Optional[str]=None):
    '''Sync persistent settings from Windows HKCU Environment registry keys authoritatively.'''

    if sys.platform != 'win32':
        return
    if os.environ.get('UNITTEST_MODE') == '1':
        return
    target_product = (agent_name or os.environ.get('ACTIVE_PRODUCT') or 'MJ').strip().lower()
    if target_product not in ('mj', 'nova', 'eleven'):
        target_product = 'mj'
    try:
        try:
            try:
                import winreg
                agent = target_product.upper()
                vars_to_sync = [f'{agent}_IS_ACTIVATED', f'{agent}_ACCESS_KEY', f'{agent}_SYSTEM_CONST_32', f'{agent}_VARIANT', f'{agent}_TIER', f'{agent}_ONBOARDING_STATUS', f'{agent}_IS_STARTUP', 'MJ_IS_ACTIVATED', 'MJ_ACCESS_KEY', 'MJ_VARIANT', 'MJ_TIER', 'MJ_CUSTOM', 'MJ_ONBOARDING_STATUS', 'MJ_IS_STARTUP', 'ELEVEN_IS_ACTIVATED', 'ELEVEN_ACCESS_KEY', 'ELEVEN_VARIANT', 'ELEVEN_TIER', 'ELEVEN_CUSTOM', 'ELEVEN_ONBOARDING_STATUS', 'ELEVEN_IS_STARTUP', 'NOVA_IS_ACTIVATED', 'NOVA_ACCESS_KEY', 'NOVA_VARIANT', 'NOVA_TIER', 'NOVA_CUSTOM', 'NOVA_AGENT_NAME', 'NOVA_ONBOARDING_STATUS', 'NOVA_IS_STARTUP', 'IS_ACTIVATED', 'ACCESS_KEY', 'SYSTEM_CONST_32', 'VARIANT', 'ACTIVE_PRODUCT', 'ACTIVE_ASSISTANT', 'IS_STARTUP', 'ONBOARDING_STATUS', 'ONBOARDING_STEP', 'GOOGLE_API_KEY', 'GROQ_API_KEY', 'OPENROUTER_API_KEY', 'USER_NAME', 'LAN', 'AGENT_NAME', 'GMAIL_ID', 'APP_PASS', 'VOICE_NAME', 'GENDER', 'WAKEWORD_ENABLED', 'MIC_DEVICE_ID']
                try:
                    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ)
                    for var in vars_to_sync:
                        pass
                    try:
                        val, _ = winreg.QueryValueEx(key, var)
                        if val and str(val).strip():
                            os.environ[var] = str(val).strip()
                        else:
                            os.environ.pop(var, None)
                    except Exception:
                        for var in vars_to_sync:
                            os.environ.pop(var, None)
                    else:
                        winreg.CloseKey(key)
                except Exception as e:
                    log.debug(f'Registry sync note: {e}')
                if agent_name or os.environ.get('ACTIVE_PRODUCT'):
                    os.environ['ACTIVE_PRODUCT'] = target_product
                    os.environ['AGENT_NAME'] = target_product.capitalize()
                    if target_product == 'nova':
                        os.environ['VOICE_NAME'] = 'Charon'
                        os.environ['NOVA_VOICE_NAME'] = 'Charon'
                        if not os.environ.get('HONORIFIC'):
                            os.environ['HONORIFIC'] = 'Sir'
                            return
                    if target_product == 'eleven':
                        os.environ['VOICE_NAME'] = 'Kore'
                        os.environ['ELEVEN_VOICE_NAME'] = 'Kore'
                        if not os.environ.get('HONORIFIC'):
                            os.environ['HONORIFIC'] = 'Boss'
                            return
                    os.environ['VOICE_NAME'] = 'Aoede'
                    os.environ['MJ_VOICE_NAME'] = 'Aoede'
                    if not os.environ.get('HONORIFIC'):
                        os.environ['HONORIFIC'] = 'Boss'
                        return
                    return
                    return
                    return
            except Exception:
                for var in vars_to_sync:
                    os.environ.pop(var, None)
        except Exception:
            os.environ.pop(var, None)
    except Exception as e:
        log.debug(f'Registry sync note: {e}')

def save_to_windows_env(key_or_dict: Any, value: Optional[str]=None):
    '''Persist settings to Windows HKCU Environment registry keys and current os.environ.'''

    if isinstance(key_or_dict, dict):
        for k, v in key_or_dict.items():
            save_to_windows_env(str(k), '' if v is None else str(v))
        return
    key_name = str(key_or_dict)
    val_str = '' if value is None else str(value)
    os.environ[key_name] = val_str
    if sys.platform == 'win32':
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_ALL_ACCESS)
            winreg.SetValueEx(key, key_name, 0, winreg.REG_SZ, val_str)
            winreg.CloseKey(key)
        except Exception as e:
            log.debug(f'Could not persist {key_name} to registry: {e}')

def sync_profile_to_env(product_name: str='MJ'):
    '''
    Reads persistent profile JSON (teacher_profile.json / nova_profile.json)
    and syncs access_key, google_api_key, and completed onboarding status
    directly into os.environ and Windows HKCU Registry if not already present.
    Ensures seamless onboarding bypass on customer installations.
    '''

    if sys.platform != 'win32':
        return
    try:
        from core.config.base_config import get_product_profile_path
        prof_p = get_product_profile_path(product_name)
        if not prof_p or not prof_p.exists():
            return
        import json
        data = json.loads(prof_p.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            return
        prefix = product_name.upper()
        placeholder_keys = {f'{product_name.lower()}-e1-xxxxxxxxxx', 'your_api_key', 'your_google_api_key', 'your_gemini_api_key', 'your_access_key', 'your_key', 'your key', 'aizasy...'}
        acc_key = str(data.get('access_key', '')).strip()
        if acc_key and acc_key.lower() not in placeholder_keys:
            if not os.environ.get(f'{prefix}_ACCESS_KEY'):
                save_to_windows_env(f'{prefix}_ACCESS_KEY', acc_key)
            if not os.environ.get('ACCESS_KEY'):
                save_to_windows_env('ACCESS_KEY', acc_key)
        g_key = str(data.get('google_api_key', '')).strip()
        if g_key and g_key.lower() not in placeholder_keys and not os.environ.get('GOOGLE_API_KEY'):
            save_to_windows_env('GOOGLE_API_KEY', g_key)
        groq_k = str(data.get('groq_api_key', '')).strip()
        if groq_k and not os.environ.get('GROQ_API_KEY'):
            save_to_windows_env('GROQ_API_KEY', groq_k)
        openr_k = str(data.get('openrouter_api_key', '')).strip()
        if openr_k and not os.environ.get('OPENROUTER_API_KEY'):
            save_to_windows_env('OPENROUTER_API_KEY', openr_k)
        onb_status = str(data.get('onboarding_status', '')).strip().lower()
        is_startup = str(data.get('is_startup', '')).strip().lower()
        if onb_status == 'completed':
            save_to_windows_env(f'{prefix}_ONBOARDING_STATUS', 'completed')
            save_to_windows_env('ONBOARDING_STATUS', 'completed')
            if is_startup in ('1', 'true', 'yes'):
                save_to_windows_env(f'{prefix}_IS_STARTUP', '1')
                save_to_windows_env('IS_STARTUP', '1')
            save_to_windows_env(f'{prefix}_IS_ACTIVATED', '1')
            save_to_windows_env('IS_ACTIVATED', '1')
            return
    except Exception as e:
        log.debug(f'sync_profile_to_env error: {e}')

