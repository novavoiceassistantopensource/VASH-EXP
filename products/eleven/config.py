'''
products/eleven/config.py — Eleven product-specific configuration.
'''

from products.base import ProductConfig, ProductBranding
from products.eleven.prompts.system_prompt import (get_system_prompt, BYE_PHRASES, EXACT_BYE, GREETING_TRIGGER)
ELEVEN_CONFIG = ProductConfig(name='eleven', display_name='Eleven', window_title='VASH — Eleven AI Companion', default_width=1200, default_height=800, icon_filename='logo.ico', default_voice='Kore', web_dir_name='ui', character_name='haru', system_prompt=get_system_prompt(), bye_phrases=BYE_PHRASES, exact_bye_phrases=EXACT_BYE, greeting_trigger=GREETING_TRIGGER, enabled_tools=['avatar', 'face_emotion'], branding=ProductBranding(name='Eleven', logo_text='El', tagline='Autonomous AI Companion & Avatar', accent_color='#c084fc', glow_color='rgba(192, 132, 252, 0.4)', character_type='live2d', voice_name='Kore', theme_vars={'brand_primary': '#c084fc', 'brand_secondary': '#38bdf8'}))
