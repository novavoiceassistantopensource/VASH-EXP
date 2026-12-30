'''
core/ai/session_resumption.py — Session Resumption token caching & reconnect state recovery.
'''

import os
import json
import logging
from typing import Optional
from core.context.session_context import get_session
log = logging.getLogger('Core.AI.Resumption')

def cache_session_token(token: str):
    '''Store session resumption token in active session.'''

    if not token:
        return
    session = get_session()
    session.session_resumption_handle = token
    log.info('🔄 Session resumption handle cached.')

def get_cached_session_token() -> Optional[str]:
    '''Retrieve active session resumption token.'''

    session = get_session()
    return session.session_resumption_handle

def clear_session_token():
    session = get_session()
    session.session_resumption_handle = None

