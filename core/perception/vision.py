'''
core/perception/vision.py — Visual target grounding and bounding box locator using Vision LLM.
'''

import os
import io
import re
import json
import base64
import logging
from typing import (Dict, Tuple, Optional, Any)
from PIL import Image
log = logging.getLogger('Core.Perception.Vision')

class VisionGrounder:
    '''Grounds natural-language visual descriptors into screen pixel coordinates.'''

    def __init__(self):
        self.api_key = os.getenv('GOOGLE_API_KEY', '').strip() or os.getenv('OPENROUTER_API_KEY', '').strip()

    def locate_target_visually(self, image: Image.Image, visual_description: str) -> Optional[Dict[str, Any]]:
        '''
        Analyzes screenshot with a vision model to find visual element matching description.
        Returns dict with {"found": True, "x": int, "y": int, "confidence": float, "box": [...]}
        '''

        img_w, img_h = image.size
        max_px = 1280
        scale = 1.0
        if max(img_w, img_h) > max_px:
            scale = max_px / max(img_w, img_h)
            proc_img = image.resize((int(img_w * scale), int(img_h * scale)), Image.Resampling.LANCZOS)
        else:
            proc_img = image
        buffer = io.BytesIO()
        proc_img.save(buffer, format='JPEG', quality=85)
        b64_data = base64.b64encode(buffer.getvalue()).decode('utf-8')
        prompt = f'\nYou are an expert GUI Computer-Use vision locator.\nAnalyze this screenshot and locate the target: "{visual_description}".\n\nRespond strictly with a JSON object in this format:\n{{\n  "found": true or false,\n  "norm_x": <horizontal center between 0.0 and 1.0>,\n  "norm_y": <vertical center between 0.0 and 1.0>,\n  "box_2d": [ymin, xmin, ymax, xmax],\n  "confidence": <0.0 to 1.0>,\n  "description": "<brief description of what was located>"\n}}\nIf the target is not visible on screen, set "found": false.\nDo not output markdown code blocks, output raw JSON only.\n'
        g_key = os.getenv('GOOGLE_API_KEY', '').strip()
        if g_key:
            try:
                from google import genai
                from google.genai import types
                cfg = types.GenerateContentConfig(automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
                response = client.models.generate_content(model='gemini-2.5-flash', contents=[types.Part.from_bytes(data=buffer.getvalue(), mime_type='image/jpeg'), prompt], config=cfg)
                txt = response.text.strip()
                res = self._parse_json_result(txt, img_w, img_h)
                if res and res.get('found'):
                    return res
            except Exception as e:
                log.debug(f'Gemini vision grounding exception: {e}')
        o_key = os.getenv('OPENROUTER_API_KEY', '').strip()
        if o_key:
            try:
                import urllib.request
                body = json.dumps({'model': 'qwen/qwen-2.5-vl-72b-instruct', 'max_tokens': 300, 'temperature': 0.1, 'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': prompt}, {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{b64_data}'}}]}]}).encode('utf-8')
                req = urllib.request.Request('https://openrouter.ai/api/v1/chat/completions', data=body, headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {o_key}', 'HTTP-Referer': 'https://github.com/ankit143659/NOVA-Windows', 'X-Title': 'NOVA Vision Grounder'}, method='POST')
                with urllib.request.urlopen(req, timeout=25) as resp:
                    resp_data = json.loads(resp.read().decode('utf-8'))
                    content = resp_data.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
                    res = self._parse_json_result(content, img_w, img_h)
                    if res and res.get('found'):
                        return res
            except Exception as e:
                log.debug(f'OpenRouter vision grounding exception: {e}')

    def _parse_json_result(self, raw_text: str, orig_w: int, orig_h: int) -> Optional[Dict[str, Any]]:
        try:
            clean = raw_text.strip()
            if clean.startswith('```'):
                clean = re.sub('^```(?:json)?\\n', '', clean)
                clean = re.sub('\\n```$', '', clean)
            data = json.loads(clean.strip())
            if not data.get('found'):
                return {'found': False}
            nx = float(data.get('norm_x', 0.5))
            ny = float(data.get('norm_y', 0.5))
            abs_x = int(nx * orig_w)
            abs_y = int(ny * orig_h)
            return {'found': True, 'x': abs_x, 'y': abs_y, 'confidence': float(data.get('confidence', 0.8)), 'description': data.get('description', ''), 'box': data.get('box_2d', [0, 0, 0, 0])}
        except Exception as e:
            log.warning(f'Failed to parse vision locator output: {raw_text} ({e})')


