'''
core/config/base_config.py — Centralized base paths, hardware ID, audio parameters, and setup status.
'''

import os
import sys
import pathlib
import json
import logging
from typing import (Dict, Any, Optional)
from shared.constants import (DEFAULT_SAMPLE_RATE, GEMINI_OUTPUT_SAMPLE_RATE, AUDIO_CHANNELS, CHUNK_SIZE, CHUNK_DURATION_MS, SILENT_PCM_40MS, DEFAULT_WS_PORT, DEFAULT_HTTP_PORT)
from core.config.env_manager import (load_dotenv, sync_registry_to_env, save_to_windows_env)
log = logging.getLogger('Core.Config')
if getattr(sys, 'frozen', False):
    BUNDLE_DIR = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(sys.executable).parent)).resolve()
    APP_DIR = pathlib.Path(sys.executable).parent.resolve()
else:
    BUNDLE_DIR = pathlib.Path(__file__).parent.parent.parent.resolve()
    APP_DIR = BUNDLE_DIR
ROOT_DIR = BUNDLE_DIR
for p in str(ROOT_DIR), str(BUNDLE_DIR), str(APP_DIR):
    if p in sys.path:
        continue
    if pathlib.Path(p).exists():
        sys.path.insert(0, p)

def get_user_data_dir(product_name: str='MJ') -> pathlib.Path:
    '''Returns the writable per-product user data directory in LocalAppData.'''

    local_appdata = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    path = pathlib.Path(local_appdata) / f'{product_name.upper()}_E2'
    try:
        path.mkdir(parents=True, exist_ok=True)
    except Exception:
        path = APP_DIR
    return path
    return path

def get_product_profile_path(product_name: str='MJ') -> pathlib.Path:
    '''Returns the profile JSON path for the specified product.'''

    user_dir = get_user_data_dir(product_name)
    fname = 'nova_profile.json' if product_name.upper() == 'NOVA' else 'teacher_profile.json'
    p = user_dir / fname
    if not p.exists():
        fallback = ROOT_DIR / 'products' / product_name.lower() / fname
        if fallback.exists():
            return fallback
    if not p.exists():
        root_fallback = ROOT_DIR / fname
        if root_fallback.exists():
            return root_fallback
    return p

USER_DATA_DIR = get_user_data_dir('MJ')
ELEVEN_DIR = ROOT_DIR / 'products' / 'eleven'
NOVA_DIR = ROOT_DIR / 'products' / 'nova'
MJ_DIR = ROOT_DIR / 'products' / 'mj'
PROFILE_PATH = get_product_profile_path('MJ')

def get_gemini_config(product_name: str='MJ') -> Dict[str, Any]:
    '''Retrieve runtime Gemini Live configuration and credentials for specific assistant.'''

    api_key = os.environ.get('GOOGLE_API_KEY', '').strip()
    p_upper = (product_name or 'MJ').strip().upper()
    default_voices = {'NOVA': 'Charon', 'ELEVEN': 'Kore', 'MJ': 'Aoede'}
    default_models = {'NOVA': 'gemini-2.5-flash-native-audio-preview-12-2025', 'ELEVEN': 'gemini-2.5-flash-native-audio-preview-12-2025', 'MJ': 'gemini-2.5-flash-native-audio-preview-12-2025'}
    voice = (os.environ.get(f'{p_upper}_VOICE_NAME') or os.environ.get(f'{p_upper}_VOICE') or default_voices.get(p_upper, 'Aoede')).strip()
    model = (os.environ.get(f'{p_upper}_MODEL') or os.environ.get('GEMINI_MODEL') or default_models.get(p_upper, 'gemini-2.5-flash-native-audio-preview-12-2025')).strip()
    if not api_key:
        try:
            prof_p = get_product_profile_path(product_name)
            if prof_p.exists():
                p_data = json.loads(prof_p.read_text(encoding='utf-8'))
                if not api_key:
                    api_key = p_data.get('google_api_key', '').strip()
                if not voice or voice in ('Aoede', 'Fenrir'):
                    saved_v = p_data.get('voice_name', '').strip()
                    if saved_v:
                        voice = saved_v
        except Exception:
            pass
    return {'api_key': api_key, 'voice': voice, 'model': model, 'input_sample_rate': DEFAULT_SAMPLE_RATE, 'output_sample_rate': GEMINI_OUTPUT_SAMPLE_RATE}

def is_custom_edition() -> bool:
    '''Return True if running in Custom VASH Edition.'''

    if '--custom' in sys.argv or '-custom' in sys.argv:
        return True
    if os.environ.get('VASH_CUSTOM_EDITION', '').strip() in ('1', 'true', 'yes', 'True'):
        return True
    if os.environ.get('CUSTOM_EDITION', '').strip() in ('1', 'true', 'yes', 'True'):
        return True
    try:
        from core.licensing.storage import get_registry_env
        reg_val = get_registry_env('VASH_CUSTOM_EDITION') or get_registry_env('CUSTOM_EDITION')
        if reg_val and reg_val.strip() in ('1', 'true', 'yes', 'True'):
            return True
    except Exception:
        pass
    for d in ROOT_DIR, BUNDLE_DIR, APP_DIR:
        if (d / '.custom_edition').exists() or (d / 'core' / '.custom_edition').exists():
            return True
    return False

def get_setup_status(product_name: str='MJ') -> Dict[str, Any]:
    '''Check activation status, onboarding status, and profile configuration for any assistant.'''

    sync_registry_to_env(product_name)
    load_dotenv()
    prefix = product_name.upper()
    custom_active = is_custom_edition()
    prof_p = get_product_profile_path(product_name)
    p = {}
    if prof_p.exists():
        try:
            p = json.loads(prof_p.read_text(encoding='utf-8'))
        except Exception:
            pass
    PLACEHOLDER_NAMES = {'your name', 'test', 'user', 'admin', 'default'}
    PLACEHOLDER_KEYS = {f'{product_name.lower()}-e1-xxxxxxxxxx', 'your_api_key', 'your_google_api_key', 'your_gemini_api_key', 'your_access_key', 'your_key', 'your key', 'aizasy...'}
    raw_google = p.get('google_api_key', '').strip()
    if raw_google.lower() in PLACEHOLDER_KEYS:
        raw_google = ''
    google_key = raw_google or os.environ.get('GOOGLE_API_KEY', '').strip()
    groq_key = p.get('groq_api_key', '').strip() or os.environ.get('GROQ_API_KEY', '').strip()
    openrouter_key = p.get('openrouter_api_key', '').strip() or os.environ.get('OPENROUTER_API_KEY', '').strip()
    user_name = p.get('name', '').strip() or p.get('user_name', '').strip() or os.environ.get('USER_NAME', '').strip()
    lan = p.get('language', '').strip() or os.environ.get('LAN', '').strip()
    raw_acc = p.get('access_key', '').strip()
    if raw_acc.lower() in PLACEHOLDER_KEYS:
        raw_acc = ''
    access_key = raw_acc or os.environ.get(f'{prefix}_ACCESS_KEY', '').strip()
    if not access_key:
        gen_key = os.environ.get('ACCESS_KEY', '').strip()
        if gen_key and prefix in gen_key.upper():
            access_key = gen_key
    gmail_id = p.get('gmail_id', '').strip() or os.environ.get('GMAIL_ID', '').strip()
    app_pass = p.get('gmail_app_pass', '').strip() or os.environ.get('APP_PASS', '').strip()
    agent_name = p.get('assistant_name', '').strip() or os.environ.get('AGENT_NAME', product_name.capitalize()).strip()
    variant = (os.environ.get(f'{prefix}_VARIANT') or os.environ.get('VARIANT') or p.get('variant') or 'elite').strip()
    voice_name = p.get('voice_name', '').strip() or os.environ.get('VOICE_NAME', 'Leda' if prefix == 'ELEVEN' else 'Aoede').strip()
    wakeword_enabled = p.get('wakeword_enabled', '').strip() or os.environ.get('WAKEWORD_ENABLED', '1').strip()
    effective_name = '' if user_name.lower().strip() in PLACEHOLDER_NAMES else user_name
    effective_google_key = '' if google_key.lower().strip() in PLACEHOLDER_KEYS else google_key
    effective_access_key = '' if access_key.lower().strip() in PLACEHOLDER_KEYS else access_key
    missing = []
    invalid = []
    is_activated = False
    activation_status = 'required'
    activation_message = 'License required.'
    local_act = os.environ.get(f'{prefix}_IS_ACTIVATED')
    if local_act == '0':
        is_activated = False
    if effective_access_key:
        try:
            from core.licensing.validator import LicenseValidator
            from core.licensing.models import ProductType, LicenseStatus
            val_res = LicenseValidator.validate_key(effective_access_key, hint_product=ProductType.from_str(product_name))
            if val_res.valid:
                is_activated = True
                activation_status = 'active'
                activation_message = val_res.message or 'License verified successfully.'
            else:
                is_activated = False
                if val_res.status == LicenseStatus.ALREADY_USED:
                    activation_status = 'already_used'
                    activation_message = val_res.message or 'This Access Key is already used on another device.'
                    invalid.append('Access Key (Already Used)')
                elif val_res.status == LicenseStatus.UNREACHABLE:
                    activation_status = 'unreachable'
                    activation_message = val_res.message or 'Licensing server unreachable. Active internet connection required.'
                    invalid.append('Access Key (Server Unreachable)')
                else:
                    activation_status = 'invalid'
                    activation_message = val_res.message or 'Invalid access key.'
                    invalid.append('Access Key (Invalid)')
        except Exception as e:
            is_activated = False
            activation_status = 'unreachable'
            activation_message = f'Licensing verification error: {e}'
            invalid.append('Access Key (Unverified)')
    else:
        missing.append('Access Key')
    if not effective_google_key:
        missing.append('Google Gemini API Key')
    if not effective_name:
        missing.append('User Name')
    if not lan:
        missing.append('Language')
    onboarding_status = str(os.environ.get(f'{prefix}_ONBOARDING_STATUS') or p.get('onboarding_status') or 'pending').strip().lower()
    is_startup_raw = str(os.environ.get(f'{prefix}_IS_STARTUP') or p.get('is_startup') or '').strip().lower()
    is_complete = is_activated and len(missing) == 0 and len(invalid) == 0 and onboarding_status == 'completed'
    is_startup = is_startup_raw in ('true', '1', 'yes') and is_complete
    if is_complete and is_startup:
        status_str = 'activated'
        user_state = 'E2_USER'
    elif is_activated:
        status_str = 'setup_required'
        user_state = 'NEW_USER' if onboarding_status != 'in_progress' else 'RESUME_ONBOARDING'
    elif activation_status == 'already_used':
        status_str = 'already_used'
        user_state = 'KEY_ALREADY_USED'
    elif activation_status == 'unreachable':
        status_str = 'unreachable'
        user_state = 'SERVER_UNREACHABLE'
    else:
        status_str = 'required'
        user_state = 'ACTIVATION_REQUIRED'
    completed_steps = []
    if is_activated:
        completed_steps.append('license_key')
    if effective_name and lan:
        completed_steps.append('profile')
    if effective_google_key:
        completed_steps.append('keys')
    return {'product': product_name, 'status': status_str, 'userState': user_state, 'is_activated': is_activated, 'isActivated': is_activated, 'accessKeyValid': is_activated, 'activation_status': activation_status, 'activationStatus': activation_status, 'activationMessage': activation_message, 'is_already_used': activation_status == 'already_used', 'is_unreachable': activation_status == 'unreachable', 'isStartup': is_startup, 'is_startup': is_startup, 'is_complete': is_complete, 'onboardingStatus': onboarding_status, 'onboarding_status': onboarding_status, 'has_api_key': bool(effective_google_key), 'apiKey': effective_google_key, 'googleKey': effective_google_key, 'google_api_key': effective_google_key, 'groqKey': groq_key, 'openrouterKey': openrouter_key, 'userName': effective_name or 'Boss', 'user_name': effective_name or 'Boss', 'lan': lan or 'Hinglish', 'accessKey': effective_access_key, 'access_key': effective_access_key, 'gmailId': gmail_id, 'gmailAppPass': app_pass, 'agentName': agent_name, 'assistant_name': agent_name, 'is_custom': custom_active, 'is_custom_mode': custom_active, 'isCustom': custom_active, 'isCustomVariant': custom_active, 'voice_name': voice_name, 'voiceName': voice_name, 'variant': variant, 'wakeword_enabled': wakeword_enabled, 'completedSteps': completed_steps, 'completed_steps': completed_steps, 'missing': missing, 'invalid': invalid}

