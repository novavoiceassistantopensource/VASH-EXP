'''
products/nova/config.py — Nova product-specific configuration.
'''

from products.base import ProductConfig, ProductBranding
from products.nova.prompts.system_prompt import (get_system_prompt, BYE_PHRASES, EXACT_BYE, GREETING_TRIGGER)
NOVA_CONFIG = ProductConfig(name='nova', display_name='NOVA', window_title='VASH — NOVA Autonomous AI', default_width=1280, default_height=820, icon_filename='nova_logo.ico', default_voice='Charon', web_dir_name='ui', system_prompt=get_system_prompt(), bye_phrases=BYE_PHRASES, exact_bye_phrases=EXACT_BYE, greeting_trigger=GREETING_TRIGGER, enabled_tools=[], branding=ProductBranding(name='Nova', logo_text='Nova', tagline='Autonomous AI Command Core', accent_color='#f59e0b', glow_color='rgba(245, 158, 11, 0.4)', character_type='waveform', voice_name='Charon', theme_vars={'brand_primary': '#f59e0b', 'brand_secondary': '#3b82f6'}))
