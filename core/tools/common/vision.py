'''

Tools/vision.py - OpenRouter Vision Intelligence Engine for Eleven, MJ, and Nova

Dedicated Backend: OpenRouter Multi-Model Vision API

Supported Modes:

  - Screen Capture & AI Analysis ("analyze_vision:screen" or specific questions)

  - Webcam / Camera Capture & AI Analysis ("analyze_vision:camera")

  - Image File Picker & AI Analysis ("analyze_vision:image")

'''

import os
import sys
import time
import json
import base64
import logging
import urllib.request
import urllib.parse
import urllib.error
import pathlib
from datetime import datetime
log = logging.getLogger('MJ.vision')
TOOL_NAME = 'analyze_vision'
TOOL_PREFIX = 'analyze_vision:'
IS_SILENT = False
TRIGGER_HINT = 'camera dekho, screen analyze karo, image analyze karo, analyze vision'
OPENROUTER_URL = 'https://openrouter.ai/api/v1/chat/completions'
MAX_IMAGE_PX = 1280
JPEG_QUALITY = 85
VISION_MODELS = ['qwen/qwen-2.5-vl-72b-instruct', 'openai/gpt-4o-mini', 'openrouter/auto', 'anthropic/claude-3-haiku']

def _get_openrouter_key() -> str:
    '''Retrieve OpenRouter API key from environment or profile files.'''

    key = os.getenv('OPENROUTER_API_KEY', '').strip()
    if key:
        return key
    possible_dirs = [pathlib.Path('.'), pathlib.Path('Eleven'), pathlib.Path('MJ'), pathlib.Path('Nova'), pathlib.Path(__file__).parent.parent]
    for pdir in possible_dirs:
        env_file = pdir / '.env'
        if env_file.exists():
            try:
                for line in env_file.read_text(encoding='utf-8').splitlines():
                    if line.strip().startswith('OPENROUTER_API_KEY='):
                        val = line.strip().split('=', 1)[1].strip().strip('"').strip("'")
                        if not val:
                            continue
                        return val
            except Exception:
                continue
            try:
                pass
            except Exception:
                continue
    for pdir in possible_dirs:
        pfile = pdir / 'teacher_profile.json'
        if pfile.exists():
            try:
                pdata = json.loads(pfile.read_text(encoding='utf-8'))
                val = pdata.get('openrouter_api_key', '').strip() or pdata.get('OPENROUTER_API_KEY', '').strip()
                if val:
                    return val
            except Exception:
                continue
    return ''

def _resize_and_encode(filepath: str) -> str:
    '''Return base64-encoded JPEG, resized to MAX_IMAGE_PX on longest edge.'''

    from PIL import Image
    import io
    with Image.open(filepath) as img:
        img = img.convert('RGB')
        w, h = img.size
        if w > MAX_IMAGE_PX or h > MAX_IMAGE_PX:
            scale = MAX_IMAGE_PX / max(w, h)
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=JPEG_QUALITY)
        return base64.b64encode(buf.getvalue()).decode('utf-8')

def _get_gemini_key() -> str:
    '''Retrieve Google API key from environment, .env, or profile files.'''

    google_key = os.getenv('GOOGLE_API_KEY', '').strip()
    if google_key and not google_key.lower().startswith('your_'):
        return google_key
    import pathlib
    import json
    possible_dirs = [pathlib.Path('.'), pathlib.Path('MJ'), pathlib.Path('Eleven'), pathlib.Path('Nova'), pathlib.Path(__file__).parent.parent, pathlib.Path(__file__).parent.parent / 'MJ']
    for pdir in possible_dirs:
        env_file = pdir / '.env'
        if env_file.exists():
            try:
                for line in env_file.read_text(encoding='utf-8').splitlines():
                    if line.strip().startswith('GOOGLE_API_KEY='):
                        val = line.strip().split('=', 1)[1].strip().strip('"').strip("'")
                        if not val:
                            continue
                        if val.lower().startswith('your_'):
                            continue
                        return val
            except Exception:
                continue
            try:
                pass
            except Exception:
                continue
    for pdir in possible_dirs:
        for fname in ('teacher_profile.json', 'profile.json', 'setup_info.json'):
            pfile = pdir / fname
            if pfile.exists():
                try:
                    pdata = json.loads(pfile.read_text(encoding='utf-8'))
                    val = (pdata.get('google_api_key') or pdata.get('GOOGLE_API_KEY') or pdata.get('googleKey') or '').strip()
                    if val and not val.lower().startswith('your_'):
                        return val
                except Exception:
                    continue
    return ''

def _get_http_port() -> str:
    '''Dynamically resolve active UI HTTP asset server port.'''

    for var in ('HTTP_PORT', 'UI_HTTP_PORT', 'MJ_HTTP_PORT'):
        val = os.getenv(var, '').strip()
        if not val:
            continue
        return val
    try:
        p_file = pathlib.Path('ports.json')
        if p_file.exists():
            data = json.loads(p_file.read_text(encoding='utf-8'))
            if data.get('http_port'):
                return str(data['http_port'])
    except Exception:
        pass
    return '5000'

def _call_gemini_vision(b64_image: str, prompt: str) -> str:
    '''Call Gemini API directly via REST.'''

    google_key = _get_gemini_key()
    if not google_key:
        raise RuntimeError('Google API key is missing. Cannot perform Gemini Vision fallback.')
    gemini_models = ['gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-1.5-flash', 'gemini-flash-latest']
    last_err = None
    for model_name in gemini_models:
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={google_key}'
        body = json.dumps({'contents': [{'parts': [{'text': prompt}, {'inlineData': {'mimeType': 'image/jpeg', 'data': b64_image}}]}]}).encode('utf-8')
        req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                candidates = data.get('candidates', [])
                if not candidates:
                    continue
        except Exception as e:
            last_err = e
            log.warning(f'Gemini Vision model {model_name} failed: {e}')
        parts = candidates[0].get('content', {}).get('parts', [])
        if not parts:
            try:
                pass
            except Exception as e:
                last_err = e
                log.warning(f'Gemini Vision model {model_name} failed: {e}')
            continue
        log.info(f'Gemini Vision API successful using {model_name}')
        try:
            pass
        except Exception as e:
            last_err = e
            log.warning(f'Gemini Vision model {model_name} failed: {e}')
        return parts[0].get('text', '').strip()
    raise RuntimeError(f'All Gemini Vision models failed. Last error: {last_err}')

def _call_openrouter_vision(api_key: str, b64_image: str, prompt: str) -> str:
    '''Try vision models on OpenRouter. Falls back immediately to Gemini REST API on failure/unauthorized.'''

    last_err = ''
    if api_key:
        if not api_key.startswith('sk-or-v1-TestKey'):
            for model in VISION_MODELS:
                body = json.dumps({'model': model, 'max_tokens': 700, 'temperature': 0.1, 'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': prompt}, {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{b64_image}'}}]}]}).encode('utf-8')
                req = urllib.request.Request(OPENROUTER_URL, data=body, headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}', 'HTTP-Referer': 'https://github.com/ankit143659/MJ-Windows', 'X-Title': 'MJ Windows Assistant'}, method='POST')
                try:
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        data = json.loads(resp.read().decode('utf-8'))
                        choice = data.get('choices', [{}])[0]
                        content = choice.get('message', {}).get('content', '').strip()
                        if content:
                            log.info('OpenRouter Vision success using ' + model)
                            return content
                except Exception as e:
                    last_err = str(e)
                    log.warning('OpenRouter Vision ' + model + ' failed: ' + str(e))
                    if '402' in last_err or '401' in last_err:
                        log.info('OpenRouter account credit limit reached or unauthorized. Jumping directly to Gemini Vision fallback.')
                try:
                    pass
                except Exception as e:
                    last_err = str(e)
                    log.warning('OpenRouter Vision ' + model + ' failed: ' + str(e))
                    if '402' in last_err or '401' in last_err:
                        log.info('OpenRouter account credit limit reached or unauthorized. Jumping directly to Gemini Vision fallback.')
                continue
        else:
            last_err = 'OpenRouter API key is missing or set to placeholder/test value.'
    log.info('OpenRouter vision skipped/failed. Trying local Gemini Vision API fallback...')
    try:
        content = _call_gemini_vision(b64_image, prompt)
        log.info('Gemini Vision API fallback successful!')
    except Exception as gemini_err:
        log.error('Gemini Vision fallback failed: ' + str(gemini_err))
        raise RuntimeError('All vision backends failed. OpenRouter error: ' + last_err + '. Gemini error: ' + str(gemini_err))
    return content

def broadcast_chat_image(image_url: str, caption: str='', extra_data: dict=None):
    '''Broadcast image preview event to all active engines/clients.'''

    msg = {'type': 'message', 'role': 'assistant', 'content': f'[IMAGE:{image_url}] {caption}'.strip(), 'ts': datetime.now().strftime('%H:%M')}
    msg_json = json.dumps(msg)
    try:
        from core.bridge.emitters import safe_bridge_emit
        safe_bridge_emit('chatUpdate', msg_json)
        if extra_data:
            safe_bridge_emit('visionResult', extra_data)
    except Exception:
        pass
    try:
        from products.nova.ui.nova_custom import safe_bridge_emit as nova_emit
        nova_emit('chatUpdate', msg_json)
        if extra_data:
            nova_emit('visionResult', extra_data)
    except Exception:
        pass
    try:
        import eleven
        eleven.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        pass
    try:
        from Eleven import eleven
        eleven.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        pass
    try:
        import mj
        mj.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        pass
    try:
        from MJ import mj
        mj.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        pass
    try:
        import nova
        nova.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        pass
    try:
        from Nova import nova
        nova.safe_bridge_emit('chatUpdate', msg_json)
    except Exception:
        return

def run(mode: str='') -> str:
    '''
    Execute vision analysis synchronously with OpenRouter or Gemini Vision and return clean description.
    Supports camera/webcam, desktop screen, or image file.
    '''

    raw_query = mode.strip()
    mode_lower = raw_query.lower()
    api_key = _get_openrouter_key()
    gemini_key = _get_gemini_key()
    if not api_key and not gemini_key:
        if not is_camera:
            return "Screen is already streamed live in real time to your vision engine. Directly observe the user's screen from your real-time visual feed and answer the user directly without any tool."
        return 'Error: Vision analysis ke liye API key nahi mili. Please Gemini ya OpenRouter API key check kijiye.'
    os.makedirs('screenshots', exist_ok=True)
    for extra_dir in ('products/nova/ui/screenshots', 'products/mj/ui/screenshots'):
        try:
            os.makedirs(extra_dir, exist_ok=True)
        except Exception:
            continue
    filepath = ''
    is_camera = any((k in mode_lower for k in ('camera', 'webcam', 'cam', 'selfie', 'chehra', 'face', 'photo', 'samne', 'capture_camera')))
    try:
        if is_camera:
            log.info('📷 Capturing webcam frame for vision analysis...')
            import cv2
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                cap = cv2.VideoCapture(1)
                if not cap.isOpened():
                    return 'Webcam access nahi ho raha hai Boss. Please check kijiye ki camera connected hai.'
            ret, frame = cap.read()
            cap.release()
            if not ret or frame is None:
                return 'Camera frame capture nahi ho paya Boss.'
            filepath = 'screenshots/camera_temp.jpg'
            cv2.imwrite(filepath, frame, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
            for extra_path in ('products/nova/ui/screenshots/camera_temp.jpg', 'products/mj/ui/screenshots/camera_temp.jpg'):
                pass
        try:
            cv2.imwrite(extra_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
        except Exception:
            pass
        else:
            custom_prompt = "You are looking through the user's webcam. Describe the person, environment, objects, and facial expressions or actions visible in front of the camera in natural Hinglish. Max 3-4 sentences."
            if any((k in mode_lower for k in ('image', 'file', 'select_image'))):
                log.info('🖼️ Opening image file dialog for vision analysis...')
                import tkinter as tk
                from tkinter import filedialog
                from PIL import Image
                root = tk.Tk()
                root.withdraw()
                root.attributes('-topmost', True)
                selected = filedialog.askopenfilename(title='Select Image for Vision Analysis', filetypes=[('Image Files', '*.jpg *.jpeg *.png *.bmp *.webp *.gif')])
                root.destroy()
                if not selected or not os.path.isfile(selected):
                    return 'Koi image select nahi hui Boss.'
                filepath = 'screenshots/image_temp.jpg'
                with Image.open(selected):
                    pass
    except Exception as err:
        log.error(f'Vision analysis failed: {err}')
        return f'Vision analysis error: {err}'
    b64 = _resize_and_encode(filepath)
    data_uri = f'data:image/jpeg;base64,{b64}'
    cache_bust = int(time.time() * 1000)
    http_port = _get_http_port()
    file_url = f'http://localhost:{http_port}/screenshots/{os.path.basename(filepath)}?t={cache_bust}'
    analysis_result = _call_openrouter_vision(api_key, b64, custom_prompt)
    log.info(f'✅ Vision analysis completed: {analysis_result[:80]}...')
    extra_data = {'mode': 'camera' if is_camera else 'screen', 'image_url': file_url, 'data_uri': data_uri, 'text': analysis_result}
    broadcast_chat_image(data_uri, f'Vision Analysis: {analysis_result}', extra_data=extra_data)
    return f'[IMAGE:{data_uri}] Vision Analysis: {analysis_result}'

# WARNING: Decompyle incomplete
