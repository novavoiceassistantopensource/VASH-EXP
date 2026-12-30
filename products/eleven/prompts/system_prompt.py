"""
products/eleven/prompts/system_prompt.py — Eleven High-Tech Voice AI & Live2D Avatar.
Binds to Eleven's authentic original prompt system with avatar motion tags and Kore voice.
"""

import os
import sys
import importlib
import logging
from typing import List
log = logging.getLogger('Products.Eleven.Prompt')
LAN = os.getenv('LAN', 'Hinglish')
AGENT_NAME = 'Eleven'
USER_NAME = 'Boss'
BYE_PHRASES = ['bye bye', 'goodbye', 'good bye', 'alvida', 'ok bye', 'okay bye', 'tata', 'bas karo', "that's all", 'thats all', 'band karo', 'band kar', 'stop karo', 'exit karo', 'quit karo', 'khatam karo', 'so jao', 'ab jao']
EXACT_BYE = ['bye', 'bye.', 'exit', 'quit', 'stop']
GREETING_TRIGGER = '\n[SESSION START — ELEVEN HEART EDITION]\nSession start karo.\nDo NOT output any spoken greeting text yet. IMMEDIATELY output ONLY the briefing tool tag [TOOL:briefing] to fetch the daily updates.\nThe spoken greeting and full update must happen AFTER you receive the briefing report.\nRules:\n- Output ONLY the tag: [TOOL:briefing]\n- No spoken words or segues in your very first response.\n'.strip()

def get_system_prompt() -> str:
    '''Returns the full authentic original Eleven prompt.'''

    os.environ['ACTIVE_PRODUCT'] = 'eleven'
    agent_name = os.getenv('AGENT_NAME') or 'Eleven'
    user_name = os.getenv('USER_NAME') or 'Boss'
    honorific = os.getenv('HONORIFIC') or 'Boss'
    voice_name = os.getenv('VOICE_NAME') or 'Kore'
    os.environ['AGENT_NAME'] = agent_name
    os.environ['USER_NAME'] = user_name
    os.environ['HONORIFIC'] = honorific
    os.environ['VOICE_NAME'] = voice_name
    base_dir = getattr(sys, '_MEIPASS', os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    if base_dir not in sys.path:
        sys.path.insert(0, base_dir)
    try:
        from products.eleven.prompts import prompt_eleven as pe
        importlib.reload(pe)
        prompt = pe.SYSTEM_PROMPT
        if agent_name != 'Eleven':
            prompt = prompt.replace('Hi, I am Eleven', f'Hi, I am {agent_name}').replace('ELEVEN — VOICE ASSISTANT', f'{agent_name.upper()} — VOICE ASSISTANT').replace('Name         : Eleven', f'Name         : {agent_name}')
    except Exception as e1:
        try:
            import Eleven.prompt as ep
            importlib.reload(ep)
            prompt = ep.SYSTEM_PROMPT
            if agent_name != 'Eleven':
                prompt = prompt.replace('Hi, I am Eleven', f'Hi, I am {agent_name}').replace('ELEVEN — VOICE ASSISTANT', f'{agent_name.upper()} — VOICE ASSISTANT').replace('Name         : Eleven', f'Name         : {agent_name}')
        except Exception as e2:
            log.warning(f'Note loading original Eleven prompt from module: {e1} / {e2}. Using fallback.')
    return prompt

SYSTEM_PROMPT = get_system_prompt()
