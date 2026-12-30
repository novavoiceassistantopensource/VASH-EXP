'''
core/ai/directedness.py — Conversational Self-Awareness & Addressing Detection Engine.
Determines whether incoming user speech is addressed to Nova (the PC assistant)
or is directed to a third party (family member, friend, phone call, colleague, self-talk, ambient chatter).
If not addressed to Nova, the assistant must stay completely silent.
'''

import re
import time
import logging
from typing import (Tuple, Dict, Any, Optional, List)
log = logging.getLogger('Core.AI.Directedness')
ACTIVE_DIALOGUE_WINDOW_SECONDS = 8.0
THIRD_PARTY_VOCATIVES = ['\\b(?:mummy|mom|maa|mataji)\\b', '\\b(?:papa|dad|pitaji)\\b', '\\b(?:bhai|bhaiya|bro|brother)\\b', '\\b(?:behen|didi|sis|sister)\\b', '\\b(?:bhabhi|chacha|chachi|uncle|aunty|mama|mami|nana|nani|dada|dadi)\\b', '\\b(?:beta|bacche|baccho|kids)\\b', '\\b(?:yaar|dost|mitr|friends|buddies)\\b', '\\b(?:guys|everyone|everybody|all of you|aap log)\\b', '\\b(?:yes\\s+boss|haan\\s+boss|ok\\s+sir|okay\\s+sir|yes\\s+sir|no\\s+sir|ji\\s+sir)\\b']
PHONE_CALL_PHRASES = ['\\b(?:hello\\s+haan|haan\\s+hello|hello\\s+kaun|kaun\\s+bol\\s+raha)\\b', '\\b(?:awaz\\s+aa\\s+rahi|awaz\\s+kat\\s+rahi|awaz\\s+nahi\\s+aa\\s+rahi)\\b', '\\b(?:am\\s+i\\s+audible|can\\s+you\\s+hear\\s+me|you\\s+are\\s+on\\s+mute)\\b', '\\b(?:baad\\s+me\\s+call|call\\s+karta\\s+hoon|call\\s+karti\\s+hoon|phone\\s+karta\\s+hoon)\\b', '\\b(?:call\\s+cut(?:\\s+ho)?\\s+gaya|call\\s+disconnect|phone\\s+kat\\s+gaya)\\b', '\\b(?:hold\\s+karna|hold\\s+par\\s+rakho|wait\\s+on\\s+call)\\b', '\\b(?:meeting\\s+join|link\\s+bhejo|link\\s+share|screen\\s+share\\s+karo)\\b', '\\b(?:thodi\\s+der\\s+me\\s+baat\\s+karte|free\\s+hoke\\s+call)\\b', '\\b(?:phone\\s+uthao|call\\s+pick\\s+karo)\\b']
IN_PERSON_DOMESTIC_PHRASES = ['\\b(?:khana\\s+laga|khana\\s+khao|khana\\s+thanda|dinner\\s+ready|lunch\\s+ready)\\b', '\\b(?:chai\\s+bana|chai\\s+piyo|chai\\s+ready|tea\\s+ready)\\b', '\\b(?:paani\\s+lana|paani\\s+de|glass\\s+paani|water\\s+bottle)\\b', '\\b(?:gate\\s+kholo|darwaza\\s+kholo|darwaza\\s+band|gate\\s+band)\\b', '\\b(?:pankha\\s+chala|pankha\\s+band|ac\\s+chala|ac\\s+band|fan\\s+on|fan\\s+off)\\b', '\\b(?:chabi\\s+kahan|remote\\s+kahan|remote\\s+dena|chabi\\s+de)\\b', '\\b(?:nahaane\\s+ja\\s+raha|market\\s+ja\\s+raha|office\\s+nikal\\s+raha)\\b', '\\b(?:kapde\\s+dho|kapde\\s+pehan|room\\s+saaf)\\b']
SELF_TALK_PHRASES = ['^(?:arey\\s+yaar|uff|oh\\s+shit|shit|damn|oh\\s+god|arre\\s+re|kya\\s+yaar|yeh\\s+kya\\s+hai)\\b', '^(?:wait\\s+wait|let\\s+me\\s+see|kahan\\s+rakh\\s+diya|kidhar\\s+gaya|mila\\s+nahi)\\b', '^(?:acha\\s+aisa\\s+hai|theek\\s+hai\\s+dekhta\\s+hoon|ek\\s+second|ek\\s+min)\\b']
ASSISTANT_VOCATIVES = ['\\bnova\\b', '\\bhey\\s+nova\\b', '\\bnova\\s+suno\\b', '\\bsun\\s+nova\\b', '\\bnova\\s+yaar\\b', '\\bnova\\s+ji\\b', '\\bnova\\s+please\\b', '\\bassistant\\b', '\\bmj\\b', '\\beleven\\b', '\\bcharon\\b']
DIRECT_ACTION_COMMANDS = ['\\b(?:open|launch|start|kholo|chalao|खोलो|खोल|खोलिए|चलाओ|चला)\\s+(?:chrome|notepad|calculator|cmd|terminal|browser|edge|spotify|youtube|whatsapp|whats\\s*app|settings|explorer|word|excel|code|vscode|व्हाट्सएप|व्हाट्स\\s*ऐप|वाट्सएप|क्रोम|नोटपैड|यूट्यूब|कैलकुलेटर)\\b', '\\b(?:close|exit|quit|band\\s+karo|hatao|बंद\\s*करो|हटाओ)\\s+(?:chrome|notepad|calculator|cmd|terminal|browser|edge|spotify|youtube|whatsapp|whats\\s*app|tab|window|app|व्हाट्सएप|व्हाट्स\\s*ऐप|वाट्सएप|क्रोम|नोटपैड|यूट्यूब|कैलकुलेटर)\\b', '(?:एक\\s*(?:काम|ाम)\\s*(?:करो|कीजिए|कीजिये)|ek\\s*k[a|aa]m\\s*karo)', '(?:जाओ|jao)\\s+.*?(?:खोलो|भेजो|करो|लिखो|bhejo|kholo|send|open)', '(?:whats\\s*app|whatsapp|व्हाट्सएप|व्हाट्स\\s*ऐप|वाट्सएप)\\s+.*?(?:hello|hi|message|मैसेज|हेलो|भेजो|bhejo|send)', '(?:भेजो|bhejo|send)\\s+(?:hello|hi|message|मैसेज|हेलो|whatsapp|whats\\s*app|व्हाट्सएप)', '(?:ko|पे|par|pe)\\s+.*?(?:hello|hi|message|मैसेज|हेलो)\\s*(?:भेजो|bhejo|send)', '(?:hello|hi|message|मैसेज|हेलो)\\s*(?:भेजो|bhejo|send)', '(?:हाँ|हां|haan|ha|yes)\\s+(?:ठीक\\s*है|theek\\s*hai)?\\s*(?:खोलो|करो|kholo|kardo|kar\\s*do|bhejo|proceed)', '(?:ठीक\\s*है|theek\\s*hai)\\s+(?:खोलो|करो|kholo|kardo|kar\\s*do|bhejo)', '\\b(?:volume|sound|awaz|आवाज़|वॉल्यूम)\\s+(?:badhao|kam\\s+karo|up|down|mute|unmute|50%|100%|full|zero|बढ़ाओ|कम\\s*करो)\\b', '\\b(?:brightness)\\s+(?:badhao|kam\\s+karo|up|down|50%|100%)\\b', '\\b(?:screenshot|screen\\s*shot)\\s+(?:lo|kheecho|capture|take|save|लो|खींचो)\\b', '\\b(?:take\\s+a?\\s*screenshot|capture\\s+(?:the\\s+)?screen)\\b', '\\b(?:lock\\s+pc|shutdown|shut\\s+down|restart|sleep)\\b', '\\b(?:minimize|maximize|tile|align)\\s+(?:window|all|desktop)\\b', '\\b(?:show\\s+desktop|desktop\\s+dikhao|डेस्कटॉप\\s*दिखाओ)\\b', '\\b(?:google\\s+search|search\\s+on\\s+google|youtube\\s+par\\s+search|search\\s+karo|सर्च\\s*करो|ढूंढो)\\b', '\\b(?:play\\s+song|gana\\s+bajao|play\\s+music|spotify\\s+par\\s+gana|गाना\\s*बजाओ)\\b', '\\b(?:send\\s+email|email\\s+bhejo|whatsapp\\s+message|message\\s+bhejo|ईमेल\\s*भेजो)\\b', '\\b(?:clean|clear|delete|remove)\\s+(?:browsing\\s+)?history\\b', '\\b(?:screen\\s+par\\s+kya\\s+hai|meri\\s+screen\\s+dekho|look\\s+at\\s+my\\s+screen|what\\s+is\\s+on\\s+my\\s+screen|स्क्रीन\\s*पर\\s*क्या\\s*है)\\b', '\\b(?:explain\\s+this\\s+code|code\\s+samjha\\s+do|error\\s+solve\\s+karo|bug\\s+fix\\s+karo)\\b', '\\b(?:weather\\s+kaisa\\s+hai|aaj\\s+ka\\s+mausam|what\\s+is\\s+the\\s+weather|aaj\\s+ki\\s+date|aaj\\s+ka\\s+day)\\b', '\\b(?:mera\\s+schedule|upcoming\\s+tasks|daily\\s+briefing)\\b', '\\b(?:tum\\s+kaun\\s+ho|who\\s+are\\s+you|what\\s+is\\s+your\\s+name|aapka\\s+naam\\s+kya\\s+hai)\\b']

class SpeechDirectednessResult:
    '''Structured verdict representing whether speech was addressed to the assistant.'''

    ''
    ''
    def __init__(self, is_addressed: bool, confidence: float, reason: str, detected_category: str='general', should_stay_silent: bool=False):
        self.is_addressed = is_addressed
        self.confidence = confidence
        self.reason = reason
        self.detected_category = detected_category
        self.should_stay_silent = should_stay_silent

    def __repr__(self) -> str:
        status = 'ADDRESSED_TO_AI' if self.is_addressed else 'NOT_ADDRESSED (STAY QUIET)'
        return f'<SpeechDirectedness: {status} ({self.confidence:.2f}) - {self.reason}>'


def analyze_speech_directedness(user_text: str, assistant_name: str='Nova', last_assistant_utterance_time: float=0.0, has_active_task: bool=False) -> SpeechDirectednessResult:
    '''
    Evaluates an utterance to determine if the speaker is addressing Nova or another party.
    
    Returns:
        SpeechDirectednessResult containing boolean is_addressed, confidence, reason, and should_stay_silent.
    '''

    text = (user_text or '').strip()
    if not text:
        return SpeechDirectednessResult(is_addressed=False, confidence=1.0, reason='Empty audio transcript', detected_category='empty', should_stay_silent=True)
    text_lower = text.lower()
    now = time.time()
    time_since_last_response = now - last_assistant_utterance_time if last_assistant_utterance_time > 0 else 9999.0
    in_dialogue_window = time_since_last_response <= ACTIVE_DIALOGUE_WINDOW_SECONDS
    asst_regex = f'\\b{re.escape(assistant_name.lower())}\\b'
    has_asst_name = bool(re.search(asst_regex, text_lower))
    if not has_asst_name:
        for av in ASSISTANT_VOCATIVES:
            if not re.search(av, text_lower):
                continue
            has_asst_name = True
            break
    if has_asst_name:
        return SpeechDirectednessResult(is_addressed=True, confidence=0.98, reason=f'Explicitly called {assistant_name} by name in utterance', detected_category='assistant_addressed', should_stay_silent=False)
    for pc_phrase in PHONE_CALL_PHRASES:
        if re.search(pc_phrase, text_lower):
            match = re.search(pc_phrase, text_lower)
            phrase = match.group(0) if match else 'phone phrase'
            return SpeechDirectednessResult(is_addressed=False, confidence=0.95, reason=f"Detected phone call / meeting speech pattern ('{phrase}')", detected_category='phone_call', should_stay_silent=True)
    for voc in THIRD_PARTY_VOCATIVES:
        if re.search(voc, text_lower):
            match = re.search(voc, text_lower)
            matched_word = match.group(0) if match else 'third party'
            return SpeechDirectednessResult(is_addressed=False, confidence=0.92, reason=f"Addressed to third-party person ('{matched_word}') in room", detected_category='third_party_person', should_stay_silent=True)
    for domestic_phrase in IN_PERSON_DOMESTIC_PHRASES:
        if re.search(domestic_phrase, text_lower):
            match = re.search(domestic_phrase, text_lower)
            phrase = match.group(0) if match else 'domestic phrase'
            return SpeechDirectednessResult(is_addressed=False, confidence=0.9, reason=f"In-person household request not intended for PC assistant ('{phrase}')", detected_category='domestic_ambient', should_stay_silent=True)
    for self_talk in SELF_TALK_PHRASES:
        if re.search(self_talk, text_lower):
            match = re.search(self_talk, text_lower)
            phrase = match.group(0) if match else 'interjection'
            if in_dialogue_window:
                if len(text.split()) <= 4:
                    return SpeechDirectednessResult(is_addressed=False, confidence=0.88, reason=f"Self-directed muttering or interjection ('{phrase}')", detected_category='self_talk', should_stay_silent=True)
    for cmd in DIRECT_ACTION_COMMANDS:
        if re.search(cmd, text_lower):
            match = re.search(cmd, text_lower)
            action_phrase = match.group(0) if match else 'system command'
            return SpeechDirectednessResult(is_addressed=True, confidence=0.94, reason=f"Direct PC / system action command detected ('{action_phrase}')", detected_category='assistant_addressed', should_stay_silent=False)
    if in_dialogue_window:
        dialogue_replies = ['^(?:haan|ha|yes|yep|yeah|sure|bilkul|kardo|kar\\s+do|proceed|ok|okay|हाँ|हां|खोलो|करो|भेजो)\\b', '^(?:theek\\s+hai|sahi\\s+hai|chalega|all\\s+good|done|ठीक\\s*है)\\b', "^(?:nahi|nah|no|cancel|mat\\s+karo|stop|rehne\\s+do|don't|नहीं|मत\\s*करो|रुको)\\b", '^(?:pehle\\s+wala|second|first|last|notepad|chrome|word|option)\\b', '^(?:shukriya|thanks|thank\\s+you|great|awesome|badhiya|sahi\\s+hai|शुक्रिया|धन्यवाद)\\b']
        for reply_pat in dialogue_replies:
            if re.search(reply_pat, text_lower):
                return SpeechDirectednessResult(is_addressed=True, confidence=0.86, reason=f'Direct conversational continuation in active dialogue window ({time_since_last_response:.1f}s ago)', detected_category='active_dialogue', should_stay_silent=False)
    if has_active_task:
        if any((w in text_lower for w in ('stop', 'cancel', 'wait', 'ruk jao', 'hold', 'ruko', 'रुको', 'रुक जाओ', 'बंद करो'))):
            return SpeechDirectednessResult(is_addressed=True, confidence=0.95, reason='Direct task interruption during active execution', detected_category='assistant_addressed', should_stay_silent=False)
    if not in_dialogue_window and not has_asst_name:
        words = text.split()
        hindi_action_verbs = ['open', 'kholo', 'play', 'search', 'volume', 'batao', 'dikhao', 'close', 'bhejo', 'खोलो', 'खोल', 'भेजो', 'भेज', 'चलाओ', 'लिखो', 'सर्च', 'दिखाओ', 'करो', 'जाओ', 'whatsapp', 'whats app', 'व्हाट्सएप', 'व्हाट्स', 'काम करो', 'काम', 'मैसेज', 'हेलो']
        if len(words) >= 3:
            if not any((action in text_lower for action in hindi_action_verbs)):
                return SpeechDirectednessResult(is_addressed=False, confidence=0.75, reason='Unsolicited conversation without assistant name or imperative command (ambient room talk)', detected_category='ambient_talk', should_stay_silent=True)
    return SpeechDirectednessResult(is_addressed=True, confidence=0.6, reason='General user utterance evaluated as addressed to assistant', detected_category='general', should_stay_silent=False)

