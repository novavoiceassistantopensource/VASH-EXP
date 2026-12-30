'''
core/events/llm_auto_reply.py — Dynamic LLM-Powered Conversational Reasoning Engine for WhatsApp Auto-Replies.

Powered exclusively by Gemini via OpenRouter (with direct Gemini fallback).
Understands incoming messages, recent chat history, sender style signals, and user custom instructions
to generate 100% genuine, natural, conversational replies with ZERO static templates or canned responses.
'''

import os
import re
import json
import time
import logging
import urllib.request
import urllib.error
from typing import (Optional, List, Dict, Any, Tuple, Union)
log = logging.getLogger('Eleven.Events.LLMAutoReply')
SYSTEM_AUTO_REPLY_PROMPT = 'You are generating a natural reply for an ongoing personal WhatsApp conversation on behalf of the user.\n\nYour task is to respond to the NEW incoming message as naturally as possible, using the recent conversation as context.\n\nDo not use canned responses.\nDo not select from a predefined response list.\nDo not produce customer-support language.\nDo not mention that you are an AI.\nDo not announce that this is an automated reply.\n\nUnderstand what the other person means first.\nThen write the response that would most naturally continue this specific conversation.\nMatch the language, tone, formality, sentence length, vocabulary, and emoji habits of this chat.\n\nDo not invent facts about the user.\nIf the conversation requires information or a decision that you do not know, do not fabricate it (e.g. where the user is, what the user ate, what the user is doing, whether the user is free, whether the user finished something). Keep it safe, natural, or neutral.\n\nCRITICAL RULES:\n1. Speak strictly in FIRST PERSON ("main", "mai", "I", "me", "mera") as the account owner. NEVER speak in third person ("Boss", "Ankit", "the user", "he is", "they are").\n2. Match the language and dialect of the conversation:\n   - If the sender texts in Hinglish (e.g. "bhai kal free hai kya? milna tha"), reply in natural, casual Hinglish.\n   - If in Hindi, reply in natural Hindi.\n   - If in English, reply in natural English.\n3. Keep the tone completely human, authentic, casual, and appropriate to the relationship (e.g. friends, family, colleagues).\n4. If a custom instruction or goal is provided (e.g. "so raha hu", "busy hu"), seamlessly integrate that status into your own first-person reply (e.g., "bhai abhi sone ja raha hu, kal baat karte h" or "thoda busy hu bhai, thodi der me call karta hu").\n5. STRICTLY FORBIDDEN:\n   - NEVER sound like an AI, virtual assistant, bot, or customer service representative.\n   - NEVER use canned phrases like "Got your message", "I will get back to you soon", "Thanks for reaching out", "Your message has been received".\n   - NEVER output multiple options, bullet points, headers, or quotes.\n   - NEVER output explanatory text, meta-commentary, greetings like "Here is a reply:", or prefixes like "Reply:".\n6. Output ONLY the EXACT single message text to be typed and sent to WhatsApp.'
BANNED_AUTO_REPLY_PHRASES = ['got your message', 'get back to you shortly', 'get back to you soon', 'thank you for your message', 'thanks for reaching out', 'your message has been received', 'i have received your message', 'please wait while i check', 'respond as soon as possible', 'noted.', "understood. i'll get back", "i'm an ai", 'automated response', 'on behalf of', 'as an ai', 'virtual assistant']

def _get_api_key(name: str) -> str:
    '''Helper to discover API keys from os.environ, teacher_profile.json, or .env.'''

    key = os.getenv(name, '').strip()
    if key:
        return key
    try:
        from core.config import (PROFILE_PATH, USER_DATA_DIR, ELEVEN_DIR)
        candidate_paths = [PROFILE_PATH, USER_DATA_DIR / 'teacher_profile.json', ELEVEN_DIR / 'teacher_profile.json', ELEVEN_DIR.parent / 'teacher_profile.json']
        for p in candidate_paths:
            if not p:
                continue
            if os.path.exists(str(p)):
                with open(str(p), 'r', encoding='utf-8') as f:
                    pdata = json.load(f)
                    val = pdata.get(name, '').strip() or pdata.get(name.lower(), '').strip()
                    if val:
                        return val
    except Exception:
        pass
    try:
        from core.config import ELEVEN_DIR
        env_files = [ELEVEN_DIR / '.env', ELEVEN_DIR.parent / '.env']
        for ef in env_files:
            if ef.exists():
                with open(str(ef), 'r', encoding='utf-8') as f:
                    for line in f:
                        if line.strip().startswith(f'{name}='):
                            line.strip().split('=', 1)[1].strip().strip('"\'')
                            return
    except Exception:
        pass
    return ''

SENSITIVE_PATTERNS = [('\\b(?:otp|one\\s*time\\s*password|verification\\s*code|security\\s*code|auth\\s*code|passcode)\\b', 'OTP or authentication verification request'), ('\\b(?:password|login\\s*credential|secret\\s*key|api\\s*key|cvv|pin\\s*number)\\b', 'Security credential or password request'), ('\\b(?:send\\s*money|transfer\\s*money|gpay|phonepe|paytm|upi\\s*id|bank\\s*transfer|paisa\\s*bhej|paise\\s*bhejde|rupees|account\\s*number|ifsc)\\b', 'Financial transaction / money transfer request'), ('\\b(?:hospital|accident|emergency|ambulance|police\\s*case)\\b', 'Urgent emergency / medical situation'), ('\\b(?:legal\\s*notice|court|lawyer|sign\\s*contract|nda)\\b', 'Legal / contractual matter')]

def is_sensitive_or_requires_human(text: str) -> Tuple[bool, str]:
    '''
    Analyzes incoming message text to determine if it involves high-stakes topics
    (OTP, banking/money transfers, passwords, emergencies, legal issues)
    that MUST NOT receive automated replies without explicit user authorization.
    '''

    if not text:
        return (False, '')
    clean = text.lower()
    for pattern, desc in SENSITIVE_PATTERNS:
        if re.search(pattern, clean, re.IGNORECASE):
            return True, desc
    return (False, '')

class LLMAutoReplyEngine:
    '''Production-grade dynamic Gemini reasoning engine for conversational WhatsApp auto-replies.'''

    def __init__(self, timeout: float=6.0):
        self.timeout = timeout

    def generate_reply(self, sender: str, incoming_message: Any, context_messages: Optional[List[Any]]=None, chat_history: Optional[List[Dict[str, Any]]]=None, custom_instruction: Optional[str]=None, user_style_hint: Optional[str]=None) -> str:
        '''
        Generates a fresh, context-aware reply using Gemini reasoning.
        Inspects recent chat context, sender style, and user instructions.
        Supports single messages or batched message bursts.
        Enforces natural conversational tone with zero static templates.
        '''

        if isinstance(incoming_message, list):
            clean_msgs = [str(m).strip() for m in incoming_message if str(m).strip()]
            if not clean_msgs:
                return ''
            combined_check = ' \n '.join(clean_msgs)
        else:
            clean_msg = str(incoming_message or '').strip()
            if not clean_msg:
                return ''
            clean_msgs = [clean_msg]
            combined_check = clean_msg
        is_sensitive, reason = is_sensitive_or_requires_human(combined_check)
        if is_sensitive:
            log.warning(f"[WA] Sensitive topic detected in message from '{sender}': {reason}. Aborting auto-reply.")
            return ''
        formatted_history = self._format_chat_context(sender, context_messages, chat_history)
        prompt = self._build_prompt(sender, clean_msgs, formatted_history, custom_instruction, user_style_hint)
        generated = self._call_llm_providers(prompt)
        validated = self._validate_and_sanitize(generated, combined_check, formatted_history)
        if validated:
            return validated
        log.warning(f"[WA] Gemini auto-reply generation returned empty or invalid response for '{sender}'")
        return ''

    def _format_chat_context(self, sender: str, context_messages: Optional[List[Any]]=None, chat_history: Optional[List[Dict[str, Any]]]=None) -> str:
        '''Assembles a coherent recent conversation string from context and history.'''

        lines = []
        if chat_history:
            for item in chat_history[-8:]:
                s = 'You' if item.get('is_user') or item.get('direction') == 'outgoing' else item.get('sender') or sender
                t = (item.get('text') or '').strip()
                if t:
                    lines.append(f'{s}: {t}')
        if context_messages:
            for m in context_messages[-8:]:
                direction = getattr(m, 'direction', '')
                text = getattr(m, 'text', str(m)).strip()
                if not text:
                    continue
                s = 'You' if direction == 'outgoing' else sender
                lines.append(f'{s}: {text}')
        deduped = []
        for line in lines:
            if not deduped or deduped[-1] != line:
                deduped.append(line)
        if deduped:
            return '\n'.join(deduped[-10:])
        return 'None (No prior messages recorded)'

    def _call_llm_providers(self, full_prompt: str) -> Optional[str]:
        '''Calls Gemini model providers (OpenRouter / Google Gemini API).'''

        return self._call_gemini_providers(full_prompt)

    def _build_prompt(self, sender: str, incoming_messages: List[str], formatted_history: str, custom_instruction: Optional[str]=None, user_style_hint: Optional[str]=None) -> str:
        '''Builds full LLM instruction prompt for Gemini, handling single messages or multi-message bursts.'''

        style_section = f'\nUSER STYLE GUIDELINES: {user_style_hint}' if user_style_hint else ''
        instruction_section = ''
        if custom_instruction and custom_instruction.strip():
            instruction_section = f'\n=== USER CONFIGURED INSTRUCTION / GOAL ===\n"{custom_instruction.strip()}"\nGuidance: Seamlessly incorporate this intent from your own personal first-person viewpoint (e.g. going to sleep, busy with work, traveling, etc.). Respond naturally as yourself, NEVER as a secretary or bot.\n'
        if len(incoming_messages) > 1:
            formatted_incoming = 'NEW INCOMING MESSAGE(S) (Sent by ' + sender.upper() + ' in a continuous burst):\n'
            for idx, msg in enumerate(incoming_messages, 1):
                formatted_incoming += f'{idx}. "{msg}"\n'
            formatted_incoming += f'\nNote: The sender sent {len(incoming_messages)} messages in a burst. Understand all of them together as one single conversational context, and generate ONE unified, natural reply.'
        else:
            formatted_incoming = f'NEW INCOMING MESSAGE FROM {sender.upper()}:\n"{incoming_messages[0]}"'
        return f'{SYSTEM_AUTO_REPLY_PROMPT}\n{style_section}{instruction_section}\n\n=== CHAT CONTEXT ===\nCHAT SENDER: {sender}\nRECENT CONVERSATION HISTORY:\n{formatted_history}\n\n{formatted_incoming}\n\nRespond to {sender} now. Output ONLY the exact single reply text to send (no quotes, no prefixes, no bullet options):'

    def _call_gemini_providers(self, full_prompt: str) -> Optional[str]:
        """
        Calls Gemini using Eleven's configured model infrastructure.
        Tries OpenRouter first, then Direct Google Gemini API with seamless model fallback.
        """

        openrouter_key = _get_api_key('OPENROUTER_API_KEY')
        if openrouter_key:
            res = self._call_openrouter(full_prompt, openrouter_key)
            if res:
                return res
        google_key = _get_api_key('GOOGLE_API_KEY')
        if google_key:
            res = self._call_gemini(full_prompt, google_key)
            if res:
                return res

    def _call_openrouter(self, prompt: str, api_key: str) -> Optional[str]:
        '''Executes REST call via OpenRouter using Gemini models.'''

        candidate_models = ['google/gemini-2.5-flash', 'google/gemini-3.5-flash', 'google/gemini-flash-latest', 'google/gemini-2.0-flash-001', 'google/gemini-flash-lite-latest']
        for model_name in candidate_models:
            try:
                url = 'https://openrouter.ai/api/v1/chat/completions'
                payload = {'model': model_name, 'messages': [{'role': 'system', 'content': SYSTEM_AUTO_REPLY_PROMPT}, {'role': 'user', 'content': prompt}], 'temperature': 0.7, 'max_tokens': 800}
                req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json', 'HTTP-Referer': 'https://eleven.local', 'X-Title': 'Eleven Assistant'})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    choices = data.get('choices', [])
                    if choices:
                        content = choices[0].get('message', {}).get('content', '').strip()
                        if content:
                            log.info(f'[WA] OpenRouter ({model_name}) reply generated successfully')
                            return content
            except urllib.error.HTTPError as he:
                log.debug(f'[WA] OpenRouter ({model_name}) HTTP error {he.code}')
            except Exception as e:
                log.debug(f'[WA] OpenRouter ({model_name}) call error: {e}')
            try:
                pass
            except urllib.error.HTTPError as he:
                log.debug(f'[WA] OpenRouter ({model_name}) HTTP error {he.code}')
            except Exception as e:
                log.debug(f'[WA] OpenRouter ({model_name}) call error: {e}')
            continue

    def _call_gemini(self, prompt: str, api_key: str) -> Optional[str]:
        '''Executes REST call using Google Gemini API with multi-model resilience.'''

        candidate_models = ['gemini-flash-latest', 'gemini-3.7-flash', 'gemini-3-flash-preview', 'gemini-3.1-flash-lite', 'gemini-3.1-flash-lite-preview', 'gemini-3.5-flash', 'gemini-flash-lite-latest', 'gemini-3.8-flash', 'gemini-2.5-flash']
        for model in candidate_models:
            try:
                url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}'
                payload = {'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {'temperature': 0.7, 'maxOutputTokens': 800, 'topP': 0.9}}
                req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    candidates = data.get('candidates', [])
                    if candidates:
                        parts = candidates[0].get('content', {}).get('parts', [])
                        if parts:
                            text = parts[0].get('text', '').strip()
                            if text:
                                log.info(f'[WA] Google Gemini ({model}) reply generated successfully')
                                return text
            except urllib.error.HTTPError as he:
                log.debug(f'[WA] Google Gemini ({model}) HTTP error {he.code}')
            except Exception as e:
                log.debug(f'[WA] Gemini call ({model}) error: {e}')
            try:
                pass
            except urllib.error.HTTPError as he:
                log.debug(f'[WA] Google Gemini ({model}) HTTP error {he.code}')
            except Exception as e:
                log.debug(f'[WA] Gemini call ({model}) error: {e}')
            continue

    def _validate_and_sanitize(self, raw_reply: Optional[str], incoming_message: str, history: str) -> Optional[str]:
        '''Validates generated reply against quality, formatting, and banned-phrase rules.'''

        if not raw_reply:
            return
        clean = raw_reply.strip()
        if clean.upper() == 'NO_REPLY':
            return ''
        clean = re.sub('<think>.*?</think>', '', clean, flags=re.DOTALL).strip()
        clean = re.sub('^```.*?\\n|```$', '', clean, flags=re.DOTALL).strip()
        prefix_pattern = '^(?:(?:reply|me|user|assistant|response|boss|eleven|hinglish|hindi|english|option \\d+):\\s*)+'
        clean = re.sub(prefix_pattern, '', clean, flags=re.IGNORECASE).strip()
        lines = [line.strip() for line in clean.splitlines() if line.strip()]
        if len(lines) > 1:
            if lines[0].startswith(('-', '*', '1.', '•', '**Option')) or 'option' in lines[0].lower():
                first_opt = lines[0]
                first_opt = re.sub('^(?:[-*•]|\\d+\\.|\\*\\*Option \\d+.*?\\*\\*)\\s*', '', first_opt).strip()
                if first_opt:
                    clean = first_opt
        clean = clean.strip('"\'` ')
        if not clean:
            return
        clean_lower = clean.lower()
        if any((bp in clean_lower for bp in BANNED_AUTO_REPLY_PHRASES)):
            log.warning(f"[WA] LLM generated banned bot phrase in reply '{clean}' — rejecting")
            return
        return clean


_auto_reply_engine: Optional[LLMAutoReplyEngine] = None

def get_llm_auto_reply_engine() -> LLMAutoReplyEngine:
    global _auto_reply_engine
    if _auto_reply_engine is None:
        _auto_reply_engine = LLMAutoReplyEngine()
    return _auto_reply_engine

# WARNING: Decompyle incomplete
