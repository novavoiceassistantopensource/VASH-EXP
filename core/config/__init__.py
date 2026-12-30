'''
core/config package.
'''

from core.config.env_manager import (load_dotenv, sync_registry_to_env, save_to_windows_env, sync_profile_to_env)
from core.config.base_config import (ROOT_DIR, BUNDLE_DIR, APP_DIR, USER_DATA_DIR, ELEVEN_DIR, NOVA_DIR, MJ_DIR, PROFILE_PATH, get_user_data_dir, get_product_profile_path, get_gemini_config, get_setup_status, is_custom_edition)
__all__ = ['load_dotenv', 'sync_registry_to_env', 'save_to_windows_env', 'sync_profile_to_env', 'ROOT_DIR', 'BUNDLE_DIR', 'APP_DIR', 'USER_DATA_DIR', 'ELEVEN_DIR', 'NOVA_DIR', 'MJ_DIR', 'PROFILE_PATH', 'get_user_data_dir', 'get_product_profile_path', 'get_gemini_config', 'get_setup_status', 'is_custom_edition']
