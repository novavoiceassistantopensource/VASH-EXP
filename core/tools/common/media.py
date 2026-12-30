'''

Tools/media.py - Universal Windows Media Playback Hotkey Controller for MJ

'''

import ctypes
import logging
log = logging.getLogger('MJ.media')
TOOL_PREFIX = 'media:'
IS_SILENT = True
VK_MEDIA_NEXT_TRACK = 176
VK_MEDIA_PREV_TRACK = 177
VK_MEDIA_STOP = 178
VK_MEDIA_PLAY_PAUSE = 179

def simulate_media_key(vk: int):
    '''Simulate a hardware media key press.'''

    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)

def run(command: str) -> str:
    command = command.strip().lower()
    try:
        if command in ('play', 'pause', 'play_pause', 'toggle'):
            simulate_media_key(VK_MEDIA_PLAY_PAUSE)
            return 'Playback toggle kar diya hai Boss.'
        if command in ('next', 'forward', 'skip'):
            simulate_media_key(VK_MEDIA_NEXT_TRACK)
            return 'Next track/video play kar diya Boss.'
        if command in ('prev', 'previous', 'back'):
            simulate_media_key(VK_MEDIA_PREV_TRACK)
            return 'Previous track/video play kar diya Boss.'
        if command == 'stop':
            simulate_media_key(VK_MEDIA_STOP)
            return 'Playback stop kar diya Boss.'
        return f"Unknown media command: '{command}'. Try 'play_pause', 'next', 'prev', or 'stop'."
    except Exception as e:
        log.error(f'Media hotkey command failed: {e}', exc_info=True)
        return f'Media command fail ho gaya Boss: {e}'

