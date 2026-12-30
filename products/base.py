'''
products/base.py — Product configuration models, ProductBranding, and ProductAdapter lifecycle hooks.
'''

from dataclasses import dataclass, field
from typing import (Optional, List, Dict, Any, Callable)
import pathlib

@dataclass
class ProductBranding:
    '''Design, branding, and theme tokens for the Universal Onboarding and UI system.'''

    name: str
    logo_text: str
    tagline: str = 'AI Assistant'
    accent_color: str = '#00e5ff'
    glow_color: str = 'rgba(0, 229, 255, 0.35)'
    bg_gradient: str = 'linear-gradient(135deg, rgba(12, 8, 26, 0.95) 0%, rgba(5, 5, 12, 0.98) 100%)'
    background_image: Optional[str] = None
    character_type: Optional[str] = None
    default_avatar: Optional[str] = None
    voice_name: str = 'Aoede'
    theme_vars: Dict[str, str] = field(default_factory=dict)
    def to_dict(self) -> Dict[str, Any]:
        return {'name': self.name, 'logo_text': self.logo_text, 'tagline': self.tagline, 'accent_color': self.accent_color, 'glow_color': self.glow_color, 'bg_gradient': self.bg_gradient, 'background_image': self.background_image, 'character_type': self.character_type, 'default_avatar': self.default_avatar, 'voice_name': self.voice_name, 'theme_vars': self.theme_vars}


@dataclass
class ProductConfig:
    name: str
    display_name: str
    window_title: str
    default_width: int = 1280
    default_height: int = 768
    icon_filename: str = 'logo.ico'
    default_voice: str = 'Aoede'
    web_dir_name: str = 'ui'
    character_name: Optional[str] = None
    system_prompt: str = ''
    bye_phrases: List[str] = field(default_factory=list)
    exact_bye_phrases: List[str] = field(default_factory=(lambda: ['bye', 'exit', 'quit', 'stop']))
    greeting_trigger: str = '[SESSION START]'
    enabled_tools: List[str] = field(default_factory=list)
    disabled_tools: List[str] = field(default_factory=list)
    branding: ProductBranding = field(default_factory=(lambda: ProductBranding(name='Assistant', logo_text='AI')))
    custom_metadata: Dict[str, Any] = field(default_factory=dict)

class ProductAdapter:
    '''
    Extensible lifecycle adapter for product-specific behaviors, character hooks,
    and UI listeners.
    '''

    def __init__(self, config: ProductConfig):
        self.config = config

    def on_startup(self, session: Any):
        '''Called immediately after session context initialization.'''

    def on_assistant_speak(self, text: str, emotion: Optional[str]=None):
        '''Hook called when assistant produces verbal output.'''

    def on_user_input(self, text: str):
        '''Hook called when user speech / text is received.'''

    def on_tool_start(self, tool_name: str, query: str):
        '''Hook called prior to tool execution.'''

    def on_tool_complete(self, tool_name: str, result: str):
        '''Hook called after tool execution completes.'''

    def on_state_change(self, old_state: str, new_state: str):
        '''Hook called on state machine transitions.'''

    def on_shutdown(self):
        '''Hook called on application exit.'''


