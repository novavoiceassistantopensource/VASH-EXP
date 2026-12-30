'''
products/mj/config.py — MJ product-specific configuration.
'''

from products.base import ProductConfig, ProductBranding
from products.mj.prompts.system_prompt import (get_system_prompt, BYE_PHRASES, EXACT_BYE, GREETING_TRIGGER)
MJ_CONFIG = ProductConfig(name='mj', display_name='MJ', window_title='VASH — MJ AI Companion', default_width=1366, default_height=768, icon_filename='logo.ico', default_voice='Aoede', web_dir_name='ui', system_prompt=get_system_prompt(), bye_phrases=BYE_PHRASES, exact_bye_phrases=EXACT_BYE, greeting_trigger=GREETING_TRIGGER, enabled_tools=['automation', 'run_automation'], branding=ProductBranding(name='MJ', logo_text='MJ', tagline='Your Autonomous AI Companion', accent_color='#00e5ff', glow_color='rgba(0, 229, 255, 0.4)', character_type='waveform', voice_name='Aoede', theme_vars={'brand_primary': '#00e5ff', 'brand_secondary': '#7928ca'}))
