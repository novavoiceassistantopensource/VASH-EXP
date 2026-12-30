'''
launcher/product_loader.py — Dynamic Product Discovery, Configuration Loader, and UI Resolver.
'''

import os
import sys
import pathlib
import importlib
import logging
from typing import Tuple, Any
from products.base import ProductConfig, ProductAdapter
from core.tools.registry import ToolRegistry
from core.config import (ROOT_DIR, BUNDLE_DIR, sync_registry_to_env)
log = logging.getLogger('Launcher.ProductLoader')

def load_product(product_name: str='mj') -> Tuple[ProductConfig, ProductAdapter, pathlib.Path]:
    '''
    Dynamically loads product configuration, registers tools, syncs environment,
    and resolves the product UI static asset directory.
    '''

    p_clean = product_name.strip().lower()
    if p_clean not in ('mj', 'nova', 'eleven'):
        p_clean = 'mj'
    sync_registry_to_env(p_clean)
    from core.config import get_product_profile_path, save_to_windows_env
    import json
    prof_p = get_product_profile_path(p_clean)
    saved_name = ''
    if prof_p.exists():
        try:
            p_data = json.loads(prof_p.read_text(encoding='utf-8'))
            saved_name = (p_data.get('assistant_name') or p_data.get('agent_name') or '').strip()
        except Exception:
            pass
    if not saved_name:
        from core.licensing.storage import get_registry_env
        saved_name = (get_registry_env(f'{p_clean.upper()}_AGENT_NAME') or get_registry_env('AGENT_NAME') or '').strip()
    final_agent_name = saved_name if saved_name else p_clean.capitalize()
    os.environ['ACTIVE_PRODUCT'] = p_clean
    os.environ['AGENT_NAME'] = final_agent_name
    os.environ['ASSISTANT_NAME'] = final_agent_name
    os.environ[f'{p_clean.upper()}_AGENT_NAME'] = final_agent_name
    if p_clean == 'nova':
        os.environ['VOICE_NAME'] = 'Charon'
        os.environ['NOVA_VOICE_NAME'] = 'Charon'
        if not os.environ.get('USER_NAME') or os.environ.get('USER_NAME') == 'Boss':
            os.environ['USER_NAME'] = 'Sir'
        os.environ['HONORIFIC'] = 'Sir'
    elif p_clean == 'eleven':
        os.environ['VOICE_NAME'] = 'Kore'
        os.environ['ELEVEN_VOICE_NAME'] = 'Kore'
        if not os.environ.get('USER_NAME'):
            os.environ['USER_NAME'] = 'Boss'
        os.environ['HONORIFIC'] = 'Boss'
    else:
        os.environ['VOICE_NAME'] = 'Aoede'
        os.environ['MJ_VOICE_NAME'] = 'Aoede'
        if not os.environ.get('USER_NAME'):
            os.environ['USER_NAME'] = 'Boss'
        os.environ['HONORIFIC'] = 'Boss'
    save_to_windows_env({'ACTIVE_PRODUCT': p_clean, 'AGENT_NAME': final_agent_name, 'VOICE_NAME': os.environ['VOICE_NAME'], 'USER_NAME': os.environ['USER_NAME'], 'HONORIFIC': os.environ['HONORIFIC']})
    mod = importlib.import_module(f'products.{p_clean}')
    product_instance = getattr(mod, 'product')
    config = getattr(mod, f'{p_clean.upper()}_CONFIG')
    try:
        prompt_mod = importlib.import_module(f'products.{p_clean}.prompts.system_prompt')
        config.system_prompt = prompt_mod.get_system_prompt()
    except Exception as pr_err:
        log.warning(f'Could not refresh dynamic system prompt for {p_clean}: {pr_err}')
    ToolRegistry.load_for(p_clean)
    ToolRegistry._active_product = p_clean.upper()
    candidates = [ROOT_DIR / 'products' / p_clean / 'ui', BUNDLE_DIR / 'products' / p_clean / 'ui', ROOT_DIR / p_clean.capitalize() / 'ui', ROOT_DIR / p_clean.capitalize()]
    ui_dir = candidates[0]
    for c in candidates:
        if not c.exists():
            continue
        ui_dir = c
        break
    log.info(f'🚀 Loaded Product: [{config.display_name}] (UI: {ui_dir}, Voice: {getattr(config, 'default_voice', 'Aoede')})')
    return config, product_instance, ui_dir

