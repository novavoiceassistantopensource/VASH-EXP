'''
products/eleven/character/avatar_controller.py — Live2D avatar motion & emotion state controller.
'''

import logging
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Products.Eleven.Character')
EMOTIONS = {'happy': 0, 'talking': 1, 'thinking': 2, 'listening': 3, 'surprised': 4, 'sad': 5}

class ElevenCharacterController:
    '''Controls Live2D animations, motion gestures, and expressions.'''

    def __init__(self):
        self.active_model = 'haru'
        self.current_motion = 0

    def trigger_motion(self, motion_index: int) -> bool:
        if 0 <= motion_index <= 7:
            self.current_motion = motion_index
            safe_bridge_emit('triggerMotion', motion_index)
            log.info(f'🎭 Live2D Motion {motion_index} triggered.')
            return True
        return False

    def trigger_emotion(self, emotion_name: str) -> bool:
        e_lower = emotion_name.strip().lower()
        idx = EMOTIONS.get(e_lower, 0)
        safe_bridge_emit('triggerEmotion', idx)
        log.info(f"🎭 Live2D Emotion '{emotion_name}' (Index: {idx}) triggered.")
        return True

    def switch_model(self, model_name: str) -> bool:
        self.active_model = model_name
        safe_bridge_emit('switchModel', model_name)
        log.info(f"🎭 Switched Live2D model to '{model_name}'.")
        return True


