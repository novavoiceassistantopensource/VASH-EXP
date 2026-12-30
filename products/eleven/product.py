'''
products/eleven/product.py — Eleven Product Implementation with Live2D character integration.
'''

import logging
from typing import Optional
from products.base import ProductAdapter
from products.eleven.config import ELEVEN_CONFIG
from products.eleven.character.avatar_controller import ElevenCharacterController
log = logging.getLogger('Products.Eleven')

class ElevenProduct(ProductAdapter):
    def __init__(self):
        super().__init__(ELEVEN_CONFIG)
        self.character = ElevenCharacterController()

    def on_startup(self, session):
        log.info('✨ [Eleven] Product Adapter initialized with Live2D Character System.')

    def on_assistant_speak(self, text: str, emotion: Optional[str]=None):
        if emotion:
            self.character.trigger_emotion(emotion)
            return
        self.character.trigger_motion(1)

    def on_user_input(self, text: str):
        self.character.trigger_emotion('listening')

    def on_tool_start(self, tool_name: str, query: str):
        self.character.trigger_emotion('thinking')


product = ElevenProduct()
