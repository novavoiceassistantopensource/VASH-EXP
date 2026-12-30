'''
core/events/policy_classifier.py — Safe Auto-Reply Policy & Message Safety Classifier.
Evaluates every incoming WhatsApp message in auto-reply mode to guarantee user safety and privacy.
'''

import re
import logging
from enum import Enum
from typing import Tuple, Optional
log = logging.getLogger('Eleven.Events.Classifier')

class PolicyDecision(str, Enum):
    SAFE_AUTO_REPLY = 'SAFE_AUTO_REPLY'
    NEEDS_USER_APPROVAL = 'NEEDS_USER_APPROVAL'
    DO_NOT_REPLY = 'DO_NOT_REPLY'

ClassificationResult = PolicyDecision
SPAM_SCAM_PATTERNS = ['\\b(lottery|winner|jackpot|betting|casino|rummy|win cash|claim prize|free money|earn \\d+ daily|telegram channel|crypto pump)\\b', '\\b(click here to claim|selected for part time|daily payout|investment scheme|earn 10000|work from home earn)\\b', '\\b(t\\.me\\/|bit\\.ly\\/|tinyurl\\.com\\/|wa\\.me\\/|gift card bonus)\\b']
SENSITIVE_APPROVAL_PATTERNS = ['\\b(bank details|bank account|acc no|account number|debit card|credit card|cvv|expiry date|card number)\\b', '\\b(password|passcode|pin|security code|login credentials|private key|secret key)\\b', '\\b(otp|one time password|verification code|auth code|2fa|verification pin)\\b', '\\b(aadhaar|pan card|ssn|id card|passport|driving license)\\b', '(?:₹|\\$|€|£|rs\\.?|inr)\\s*\\d+', '\\b\\d+\\s*(?:rupaye|rupees|bucks|paisa|paise|k)\\b', '\\b(transfer ₹?\\d+|pay ₹?\\d+|send ₹?\\d+|transfer \\d+|pay \\d+|send \\d+)\\b', '(?:bhej de|bhej do|bhejna|transfer kar|transfer karo)\\s*(?:₹|\\$|rs\\.?|inr)?\\s*\\d+', '(?:₹|\\$|rs\\.?|inr)?\\s*\\d+\\s*(?:bhej de|bhej do|bhejna|transfer kar|transfer karo|daal de|daal do)', '\\b(money|payment|pay|transfer|rupees|rs\\.?|inr|\\$|dollar|salary|advance|loan|lend|borrow|upi|gpay|phonepe|paytm)\\b', '\\b(paisa|paise|udhaar|kharcha|ifsc|cheque|invoice)\\b', '\\b(bhejo|bhejna|send|share|give)\\s+(paise|paisa|rupaye|money|cash|amount|bank|otp|password|credentials|code|details)\\b', '\\b(paise|paisa|rupaye|money|cash|amount|bank|otp|password|credentials)\\s+(bhejo|bhej do|bhejna|transfer karo|send|daal do|daal de)\\b', '\\b(send me your|give me your|share your)\\s+(bank|account|otp|password|pin|details|cvv|card)\\b', '\\b(contract|agreement|nda|legal|court|police|lawyer|notice|lawsuit|dispute|penalty)\\b', '\\b(quotation|proposal|budget|deal|partnership|business offer|job offer|salary discussion|sign here|sign this|commit)\\b', '\\b(confirm order|purchase|buy this|finalize booking|cancel booking|terminate)\\b', '\\b(confirm the meeting|confirm meeting|cancel meeting|cancel the booking)\\b', '\\b(doctor|prescription|medicine|tablets|hospital|emergency|surgery|disease|medical report|illness)\\b', '\\b(urgent|asap|emergency|consequence|threat|angry|dispute|fight|complaint|cancel immediately|broken|warning)\\b', '\\b(gussa|naraz|shikayat|ladai|police me|report karunga|fraud)\\b']
SAFE_CONVERSATIONAL_PATTERNS = ['\\b(hi|hello|hey|hola|namaste|pranam|good morning|good afternoon|good evening|good night|gm|gn)\\b', "\\b(how are you|kya haal|kya haal hai|kaise ho|sab theek|what's up|whats up|wassup)\\b", '\\b(where are you|kahan ho|kidhar ho|are you free|free ho|free tonight|free today|available ho|available tonight)\\b', '\\b(see you|milte hain|kal milenge|talk to you later|ttyl|bye|alvida)\\b', '\\b(ok|okay|thik hai|theek hai|sure|done|cool|yep|yes|haan|ha|no|nahi)\\b', '\\b(thanks|thank you|shukriya|dhanyawaad|welcome)\\b', '\\b(are you coming|aa rahe ho|coming tomorrow|pahunch gaye|reach ho gaye|running late)\\b', '\\b(send the file|file bhejna|doc bhej do|pdf bhejo|share karo|can you send that file)\\b']

class PolicyClassifier:
    '''Classifies message safety for auto-reply engine.'''

    @staticmethod
    def classify(sender_or_msg: str, message: Optional[str]=None) -> Tuple[PolicyDecision, str]:
        '''
        Classifies message into SAFE_AUTO_REPLY, NEEDS_USER_APPROVAL, or DO_NOT_REPLY.
        Returns (PolicyDecision, reason).
        '''

        if message is None:
            actual_msg = sender_or_msg
            sender = ''
        else:
            sender = sender_or_msg
            actual_msg = message
        clean_msg = (actual_msg or '').strip().lower()
        if not clean_msg:
            return PolicyDecision.NEEDS_USER_APPROVAL, 'Empty or unreadable message text'
        for pattern in SPAM_SCAM_PATTERNS:
            if re.search(pattern, clean_msg, re.IGNORECASE):
                log.info(f'[WA] POLICY_DECISION=DO_NOT_REPLY (Spam/Scam detected: {pattern})')
                return PolicyDecision.DO_NOT_REPLY, 'Detected potential spam or suspicious content'
        for pattern in SENSITIVE_APPROVAL_PATTERNS:
            if re.search(pattern, clean_msg, re.IGNORECASE):
                log.info(f'[WA] POLICY_DECISION=NEEDS_USER_APPROVAL (Sensitive topic matched: {pattern})')
                return PolicyDecision.NEEDS_USER_APPROVAL, f'Message mentions sensitive topic ({pattern})'
        for pattern in SAFE_CONVERSATIONAL_PATTERNS:
            if re.search(pattern, clean_msg, re.IGNORECASE):
                log.info('[WA] POLICY_DECISION=SAFE_AUTO_REPLY (Simple conversational pattern matched)')
                return PolicyDecision.SAFE_AUTO_REPLY, 'Safe standard conversational query'
        if len(clean_msg) < 60:
            if not any((k in clean_msg for k in ('http', 'link', 'transfer', 'urgent', 'account', 'bank'))):
                log.info('[WA] POLICY_DECISION=SAFE_AUTO_REPLY (Short low-risk message)')
                return PolicyDecision.SAFE_AUTO_REPLY, 'Short low-risk conversational text'
        log.info('[WA] POLICY_DECISION=NEEDS_USER_APPROVAL (Conservative failsafe)')
        return PolicyDecision.NEEDS_USER_APPROVAL, 'Uncertain context requires Boss approval'


