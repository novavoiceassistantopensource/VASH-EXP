'''
core/events/rules_manager.py — Persistent WhatsApp Monitoring & Auto-Reply Rule Manager.
Manages global monitoring preferences, per-chat rules, auto-reply permissions, and last-reply tracking.
Rules survive application restarts via whatsapp_rules.json.
Integrates with IdentityResolver for authoritative contact identity resolution.
'''

import os
import time
import json
import logging
import threading
from datetime import datetime
from typing import (Dict, Any, Optional, List, Tuple)
from core.config import USER_DATA_DIR, ELEVEN_DIR
from core.events.identity_resolver import (get_identity_resolver, IdentityResolver, ContactIdentity, names_fuzzy_match)
log = logging.getLogger('Eleven.Events.Rules')

def _get_rules_file():
    target_dir = USER_DATA_DIR if USER_DATA_DIR.exists() else ELEVEN_DIR
    return target_dir / 'whatsapp_rules.json'

DEFAULT_RULES = {'monitoring_enabled': True, 'announcements_enabled': True, 'announcement_mode': 'name_and_message', 'global_auto_reply': False, 'auto_reply_enabled': False, 'auto_reply_mode': 'selected', 'reply_tone': 'natural', 'custom_instruction': '', 'global_custom_response': {'source': 'whatsapp', 'scope': 'global', 'mode': 'custom_response', 'enabled': False, 'instruction': '', 'exact_message': '', 'include_name': True, 'target_group': 'all'}, 'show_auto_reply_notifications': True, 'voice_announce_auto_reply': False, 'chat_rules': {}, 'ai_processing_enabled': True, 'show_message_preview': True, 'require_confirmation_sensitive': True, 'schedule': {'working_hours_only': False, 'start_hour': 9, 'end_hour': 18}}

class RulesManager:
    '''Thread-safe rule management for WhatsApp companion and auto-reply engine.'''

    def __init__(self, file_path=None, filepath=None, identity_resolver: Optional[IdentityResolver]=None, resolver: Optional[IdentityResolver]=None):
        self.file_path = file_path or filepath or _get_rules_file()
        self.identity_resolver = identity_resolver or resolver or get_identity_resolver()
        self._lock = threading.RLock()
        self._rules = json.loads(json.dumps(DEFAULT_RULES))
        self._last_mtime = 0.0
        self._recent_replies = {}
        self._processed_messages = {}
        self.load()

    def _check_reload(self):
        '''Reloads from disk if another process or thread updated whatsapp_rules.json.'''

        try:
            if os.path.exists(str(self.file_path)):
                mtime = os.path.getmtime(str(self.file_path))
                if mtime > self._last_mtime:
                    self.load()
                    return
                return
        except Exception:
            pass

    def load(self):
        with self._lock:
            if os.path.exists(str(self.file_path)):
                try:
                    with open(str(self.file_path), 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        if isinstance(data, dict):
                            self._rules.update(data)
                            self._last_mtime = os.path.getmtime(str(self.file_path))
                            log.info(f'Loaded WhatsApp rules from {self.file_path}')
                except Exception as e:
                    log.warning(f'Failed to load whatsapp_rules.json: {e}')
            else:
                self.save()

    def save(self):
        with self._lock:
            try:
                os.makedirs(os.path.dirname(str(self.file_path)), exist_ok=True)
                with open(str(self.file_path), 'w', encoding='utf-8') as f:
                    json.dump(self._rules, f, indent=2, ensure_ascii=False)
                if os.path.exists(str(self.file_path)):
                    self._last_mtime = os.path.getmtime(str(self.file_path))
            except Exception as e:
                log.error(f'Failed to save whatsapp_rules.json: {e}')

    def is_monitoring_enabled(self) -> bool:
        with self._lock:
            self._check_reload()
            return bool(self._rules.get('monitoring_enabled', True))

    def set_monitoring_enabled(self, enabled: bool) -> str:
        with self._lock:
            self._rules['monitoring_enabled'] = enabled
            self.save()
            log.info(f'[WA] MONITORING_{'ON' if enabled else 'OFF'}')
            return "Done boss. I'll keep an eye on WhatsApp." if enabled else 'Done boss. WhatsApp monitoring has been stopped.'

    def is_global_auto_reply_enabled(self) -> bool:
        with self._lock:
            self._check_reload()
            return bool(self._rules.get('global_auto_reply', False))

    def set_global_auto_reply(self, enabled: bool) -> str:
        with self._lock:
            self._rules['global_auto_reply'] = enabled
            self.save()
            log.info(f'[WA] GLOBAL_AUTO_REPLY={'ON' if enabled else 'OFF'}')
            return 'Done boss. I will automatically reply to normal messages.' if enabled else 'Done boss. Global auto-reply is now disabled.'

    def set_global_auto_reply_enabled(self, enabled: bool) -> str:
        return self.set_global_auto_reply(enabled)

    def should_voice_announce_auto_reply(self) -> bool:
        with self._lock:
            self._check_reload()
            if not self._rules.get('announcements_enabled', True):
                return False
            if self._rules.get('announcement_mode', 'off') == 'off':
                return False
            return bool(self._rules.get('voice_announce_auto_reply', False)) or bool(self._rules.get('announcements_enabled', True))

    def set_voice_announce_auto_reply(self, enabled: bool) -> str:
        with self._lock:
            self._rules['voice_announce_auto_reply'] = enabled
            self.save()
            return f'Done boss. Auto-reply voice announcements {'enabled' if enabled else 'disabled'}.'

    def is_global_custom_response_enabled(self) -> bool:
        with self._lock:
            self._check_reload()
            cr = self._rules.get('global_custom_response', {})
            return bool(cr.get('enabled', False) and (cr.get('instruction') or cr.get('exact_message')))

    def get_global_custom_response(self) -> Dict[str, Any]:
        with self._lock:
            self._check_reload()
            return self._rules.get('global_custom_response', {'source': 'whatsapp', 'scope': 'global', 'mode': 'custom_response', 'enabled': False, 'instruction': '', 'exact_message': '', 'include_name': True, 'target_group': 'all'})

    def set_global_custom_response(self, instruction: str='', exact_message: str='', include_name: bool=True, target_group: str='all', enabled: bool=True) -> str:
        with self._lock:
            self._rules['global_custom_response'] = {'source': 'whatsapp', 'scope': 'global', 'mode': 'custom_response', 'enabled': enabled, 'instruction': instruction.strip(), 'exact_message': exact_message.strip(), 'include_name': include_name, 'target_group': target_group.strip().lower(), 'updated_at': datetime.now().isoformat()}
            self.save()
            log.info(f"[WA] GLOBAL_CUSTOM_RESPONSE set: instr='{instruction}' exact='{exact_message}' enabled={enabled}")
            msg = exact_message.strip() or instruction.strip()
            return f"Theek hai boss, ab jo bhi WhatsApp par message karega usko auto-response bhej diya jayega: '{msg}'."

    def disable_global_custom_response(self) -> str:
        with self._lock:
            if 'global_custom_response' in self._rules:
                self._rules['global_custom_response']['enabled'] = False
                self._rules['global_custom_response']['updated_at'] = datetime.now().isoformat()
                self.save()
            log.info('[WA] GLOBAL_CUSTOM_RESPONSE disabled.')
        return 'Done boss, WhatsApp global custom response band kar diya gaya hai.'

    def can_notify(self, contact_name: str='', chat_id: str='') -> bool:
        '''Check if notification/alert is allowed for this contact under current rules.'''

        if not self.is_monitoring_enabled():
            return False
        rule = self.get_chat_rule(contact_name, chat_id=chat_id)
        if rule:
            return bool(rule.get('enabled', True))
        return True

    def can_auto_reply(self, contact_name: str='', chat_id: str='') -> bool:
        '''Check if auto-replying is authorized for this contact under current rules.'''

        if not self.is_monitoring_enabled():
            return False
        rule = self.get_chat_rule(contact_name, chat_id=chat_id)
        if rule and rule.get('enabled', True):
            return rule.get('mode') == 'auto_reply'
        return self.is_global_auto_reply_enabled()

    def get_chat_rule(self, contact_name: str, chat_id: str='') -> Optional[Dict[str, Any]]:
        '''
        Looks up automation rule by:
        1. Authoritative chat_id
        2. Resolved Identity chat_id / aliases
        3. Exact resolved_chat_name / display name
        4. User label / alias
        '''

        if not contact_name and not chat_id:
            return
        with self._lock:
            self._check_reload()
            chat_rules = self._rules.get('chat_rules', {})
            clean_name = contact_name.lower().strip() if contact_name else ''
            if chat_id and chat_id in chat_rules:
                return chat_rules[chat_id]
            if clean_name and clean_name in chat_rules:
                return chat_rules[clean_name]
            if clean_name:
                ident = self.identity_resolver.match_incoming_event(contact_name, chat_id=chat_id)
                if ident:
                    if ident.chat_id in chat_rules:
                        return chat_rules[ident.chat_id]
                    resolved_key = ident.resolved_chat_name.lower().strip()
                    if resolved_key in chat_rules:
                        return chat_rules[resolved_key]
                    for a in ident.aliases:
                        if a not in chat_rules:
                            continue
                        chat_rules[a]
                        return
            for rkey, rule in chat_rules.items():
                r_chat_id = rule.get('chat_id', '')
                r_resolved = rule.get('resolved_chat_name', '').lower().strip()
                r_label = rule.get('user_label', '').lower().strip()
                r_scope = rule.get('chat_scope', '').lower().strip()
                r_aliases = [a.lower().strip() for a in rule.get('aliases', [])]
                matched_rule = None
                if chat_id and r_chat_id and r_chat_id == chat_id:
                    matched_rule = rule
                elif clean_name:
                    if clean_name in (r_resolved, r_label, r_scope) or clean_name in r_aliases:
                        matched_rule = rule
                    else:
                        clean_alnum = ''.join((c for c in clean_name if c.isalnum()))
                        res_alnum = ''.join((c for c in r_resolved if c.isalnum()))
                        if clean_alnum and res_alnum and clean_alnum == res_alnum:
                            matched_rule = rule
                if not matched_rule:
                    continue
                exp = matched_rule.get('expiry_timestamp')
                if exp and time.time() > float(exp):
                    matched_rule['mode'] = 'notify'
                    matched_rule['enabled'] = False
                matched_rule
                return
            if clean_name:
                for rkey, rule in chat_rules.items():
                    r_resolved = rule.get('resolved_chat_name', '')
                    r_scope = rule.get('chat_scope', '')
                    for target in r_resolved, r_scope:
                        if not target:
                            continue
                        if not names_fuzzy_match(target, contact_name):
                            continue
                        exp = rule.get('expiry_timestamp')
                        if exp and time.time() > float(exp):
                            rule['mode'] = 'notify'
                            rule['enabled'] = False
                        rule
                        return

    def set_chat_rule(self, contact_name: str, mode: str='notify', enabled: bool=True, priority: str='HIGH', explicit_chat_id: str='', instruction: str='', exact_message: str='', duration_seconds: Optional[float]=None) -> str:
        '''
        Resolves contact identity BEFORE creating/updating rule.
        Maintains independent per-contact rules with custom instructions and optional temporary expiry.
        '''

        if not contact_name or not contact_name.strip():
            return 'Boss, please specify contact name.'
        raw_name = contact_name.strip()
        res = self.identity_resolver.resolve_chat(raw_name)
        if res.status == 'ambiguous':
            return res.message
        ident = res.identity
        if not ident:
            from core.events.identity_resolver import normalize_contact_name
            ident = self.identity_resolver.register_or_update_contact(display_name=raw_name.title(), chat_id=explicit_chat_id, user_label=raw_name.title(), aliases=[raw_name.lower(), normalize_contact_name(raw_name)])
        else:
            self.identity_resolver.link_alias(raw_name.lower(), ident.resolved_chat_name, chat_id=ident.chat_id)
        resolved_display = ident.resolved_chat_name
        target_chat_id = explicit_chat_id or ident.chat_id
        clean_key = target_chat_id
        expiry_ts = time.time() + float(duration_seconds) if duration_seconds else None
        with self._lock:
            if 'chat_rules' not in self._rules:
                self._rules['chat_rules'] = {}
            rule_payload = {'source': 'whatsapp', 'chat_id': target_chat_id, 'resolved_chat_name': resolved_display, 'user_label': raw_name.title(), 'chat_scope': resolved_display, 'aliases': ident.aliases if ident else [raw_name.lower()], 'mode': mode, 'enabled': enabled, 'priority': priority, 'instruction': instruction.strip(), 'exact_message': exact_message.strip(), 'expiry_timestamp': expiry_ts, 'duration_seconds': duration_seconds, 'updated_at': datetime.now().isoformat()}
            self._rules['chat_rules'][clean_key] = rule_payload
            self._rules['chat_rules'][resolved_display.lower().strip()] = rule_payload
            if raw_name.lower().strip() != resolved_display.lower().strip():
                self._rules['chat_rules'][raw_name.lower().strip()] = rule_payload
            self.save()
            time_desc = f' ({int(duration_seconds)} seconds ke liye)' if duration_seconds else ''
            instr_desc = f" with instruction '{instruction}'" if instruction else ''
            if mode == 'auto_reply' and enabled:
                return f'Theek hai boss, {resolved_display} ke messages ka auto-reply on kar diya{time_desc}{instr_desc}.'
            if mode == 'custom_response' and enabled:
                msg = exact_message or instruction
                return f"Theek hai boss, {resolved_display} ko message aane par ye reply bhejenge: '{msg}'{time_desc}."
            if mode == 'notify' and enabled:
                return f"Done boss. I'll watch {resolved_display}'s messages and inform you."
            return f'Done boss. Rule updated for {resolved_display}.'

    def disable_chat_auto_reply(self, contact_name: str) -> str:
        if not contact_name or not contact_name.strip():
            return 'Boss, please specify contact name.'
        raw_name = contact_name.strip()
        res = self.identity_resolver.resolve_chat(raw_name)
        if res.status == 'ambiguous':
            return res.message
        ident = res.identity
        target_name = ident.resolved_chat_name if ident else raw_name
        target_chat_id = ident.chat_id if ident else f'c_{raw_name.lower()}'
        with self._lock:
            chat_rules = self._rules.get('chat_rules', {})
            found = False
            keys_to_update = [target_chat_id, target_name.lower().strip(), raw_name.lower().strip()]
            for k in keys_to_update:
                if k in chat_rules:
                    chat_rules[k]['mode'] = 'notify'
                    found = True
            for k, rule in list(chat_rules.items()):
                r_resolved = rule.get('resolved_chat_name', '').lower()
                r_label = rule.get('user_label', '').lower()
                if raw_name.lower() in (r_resolved, r_label):
                    rule['mode'] = 'notify'
                    found = True
            if found:
                self.save()
                log.info(f'[WA] AUTO_REPLY_DISABLED for {target_name}')
                return f'Done boss. Stopped automatically replying to {target_name}.'
            return f'Boss, {raw_name} ke liye koi auto-reply rule active nahi tha.'

    def disable_all_auto_replies(self) -> str:
        with self._lock:
            self._rules['global_auto_reply'] = False
            chat_rules = self._rules.get('chat_rules', {})
            for k, rule in chat_rules.items():
                if rule.get('mode') == 'auto_reply':
                    rule['mode'] = 'notify'
            self.save()
            log.info('[WA] ALL_AUTO_REPLIES_DISABLED')
        return 'Done boss. All WhatsApp auto-replies have been disabled.'

    def delete_chat_rule(self, contact_name: str) -> str:
        clean_key = contact_name.lower().strip()
        with self._lock:
            chat_rules = self._rules.get('chat_rules', {})
            deleted = False
            for k in list(chat_rules.keys()):
                rule = chat_rules[k]
                if clean_key in (k, rule.get('resolved_chat_name', '').lower(), rule.get('user_label', '').lower()):
                    del chat_rules[k]
                    deleted = True
            if deleted:
                self.save()
                return f'Done boss. Removed rule for {contact_name}.'
            return f'Boss, {contact_name} ke liye koi rule nahi mila.'

    def record_last_reply(self, contact: str, incoming: str, reply: str, status: str='sent'):
        with self._lock:
            clean_key = contact.lower().strip()
            self._recent_replies[clean_key] = {'contact': contact, 'incoming': incoming, 'reply': reply, 'status': status, 'timestamp': datetime.now().isoformat(), 'time_str': datetime.now().strftime('%H:%M')}

    def get_last_reply(self, contact: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            clean_key = contact.lower().strip()
            if clean_key in self._recent_replies:
                return self._recent_replies[clean_key]
            for k, val in self._recent_replies.items():
                if clean_key in k or k in clean_key:
                    val
                    return

    def record_processed_message(self, chat_id: str, message_text: str, message_id: str='', timestamp: str=''):
        '''Maintains per-chat state for exact recurring message identification.'''

        import hashlib
        with self._lock:
            key = (chat_id or '').lower().strip()
            msg_hash = hashlib.sha256((message_text or '').strip().encode('utf-8', errors='ignore')).hexdigest()[:16]
            self._processed_messages[key] = {'chat_id': chat_id, 'last_processed_message_id': message_id, 'last_processed_timestamp': timestamp or datetime.now().isoformat(), 'last_processed_message_hash': msg_hash, 'last_processed_text': message_text.strip()}

    def is_message_already_processed(self, chat_id: str, message_text: str='', message_id: str='', max_age_seconds: float=15.0) -> bool:
        '''Checks if exact identical message or message_id was already processed recently for this chat.'''

        import hashlib
        if chat_id:
            if not message_text and not message_id:
                return False
        with self._lock:
            key = chat_id.lower().strip()
            entry = self._processed_messages.get(key)
            if not entry:
                return False
            if message_id and entry.get('last_processed_message_id') == str(message_id):
                return True
            if message_text:
                clean_text = message_text.strip()
                curr_hash = hashlib.sha256(clean_text.encode('utf-8', errors='ignore')).hexdigest()[:16]
                if entry.get('last_processed_message_hash') == curr_hash:
                    ts_str = entry.get('last_processed_timestamp', '')
                    try:
                        t = datetime.fromisoformat(ts_str).timestamp()
                        if time.time() - t < max_age_seconds:
                            return True
                    except Exception:
                        pass
        return False

    def get_last_processed_message(self, chat_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            key = (chat_id or '').lower().strip()
            return self._processed_messages.get(key)

    def add_chat_history(self, chat_key: str, text: str, sender: str, is_user: bool=False, timestamp: Optional[float]=None):
        '''Maintains rolling conversation history per chat for contextual LLM auto-reply reasoning.'''

        if not chat_key or not text:
            return
        with self._lock:
            if not hasattr(self, '_chat_history'):
                self._chat_history = {}
            k = chat_key.lower().strip()
            if k not in self._chat_history:
                self._chat_history[k] = []
            entry = {'sender': sender, 'text': text.strip(), 'is_user': is_user, 'timestamp': timestamp or time.time(), 'time_str': datetime.now().strftime('%H:%M')}
            self._chat_history[k].append(entry)
            if len(self._chat_history[k]) > 25:
                self._chat_history[k] = self._chat_history[k][-25:]

    def get_chat_history(self, chat_key: str, limit: int=10) -> List[Dict[str, Any]]:
        '''Retrieves recent rolling conversation history for a given contact or chat.'''

        if not chat_key:
            return []
        with self._lock:
            if not hasattr(self, '_chat_history'):
                self._chat_history = {}
            k = chat_key.lower().strip()
            keys_to_check = [k]
            ident = self.identity_resolver.match_incoming_event(chat_key)
            if ident:
                if ident.chat_id:
                    keys_to_check.append(ident.chat_id.lower().strip())
                if ident.resolved_chat_name:
                    keys_to_check.append(ident.resolved_chat_name.lower().strip())
                for a in getattr(ident, 'aliases', []):
                    keys_to_check.append(a.lower().strip())
            for ck in keys_to_check:
                if ck not in self._chat_history:
                    continue
                if not self._chat_history[ck]:
                    continue
                list(self._chat_history[ck][-limit:])
                return
            return []

    def set_working_hours_schedule(self, working_hours_only: bool, start_hour: int=9, end_hour: int=18) -> str:
        with self._lock:
            self._rules['schedule'] = {'working_hours_only': working_hours_only, 'start_hour': start_hour, 'end_hour': end_hour}
            self.save()
            if working_hours_only:
                return f'Done boss. Auto-replies restricted to working hours ({start_hour}:00 to {end_hour}:00).'
        return 'Done boss. Auto-replies schedule restriction removed.'

    def is_within_schedule(self) -> bool:
        with self._lock:
            self._check_reload()
            sched = self._rules.get('schedule', {})
            if not sched.get('working_hours_only', False):
                return True
            current_hour = datetime.now().hour
            return sched.get('start_hour', 9) <= current_hour < sched.get('end_hour', 18)

    def get_all_rules_summary(self) -> str:
        with self._lock:
            self._check_reload()
            mon = 'ON' if self._rules.get('monitoring_enabled', True) else 'OFF'
            global_ar = 'ON' if self._rules.get('global_auto_reply', False) else 'OFF'
            lines = [f'WhatsApp Monitoring: {mon}', f'Global Auto-Reply: {global_ar}']
            chat_rules = self._rules.get('chat_rules', {})
            seen_scopes = set()
            if chat_rules:
                lines.append('Chat Rules:')
                for k, r in chat_rules.items():
                    name = r.get('resolved_chat_name', r.get('chat_scope', k))
                    if name in seen_scopes:
                        continue
                    seen_scopes.add(name)
                    mode = r.get('mode', 'notify')
                    st = 'Auto Reply ON' if mode == 'auto_reply' else 'Notify only'
                    lines.append(f'• {name} ➔ {st}')
            else:
                lines.append('No specific per-chat rules active.')
            return '\n'.join(lines)

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            self._check_reload()
            return json.loads(json.dumps(self._rules))

    def get_whatsapp_settings(self) -> Dict[str, Any]:
        '''Returns structured WhatsApp configuration dictionary for UI and automation pipelines.'''

        with self._lock:
            self._check_reload()
            chat_rules = self._rules.get('chat_rules', {})
            unique_contacts = {}
            for k, rule in chat_rules.items():
                name = rule.get('resolved_chat_name') or rule.get('user_label') or k
                if name not in unique_contacts:
                    unique_contacts[name] = rule
            try:
                from core.events.message_scheduler import get_message_scheduler
                schedules = get_message_scheduler().list_scheduled()
            except Exception:
                schedules = []
        return {'monitoring_enabled': bool(self._rules.get('monitoring_enabled', True)), 'announcements_enabled': bool(self._rules.get('announcements_enabled', True)), 'announcement_mode': str(self._rules.get('announcement_mode', 'name_and_message')), 'auto_reply_enabled': bool(self._rules.get('auto_reply_enabled', self._rules.get('global_auto_reply', False))), 'global_auto_reply': bool(self._rules.get('global_auto_reply', False)), 'auto_reply_mode': str(self._rules.get('auto_reply_mode', 'selected')), 'reply_tone': str(self._rules.get('reply_tone', 'natural')), 'custom_instruction': str(self._rules.get('custom_instruction', '')), 'ai_processing_enabled': bool(self._rules.get('ai_processing_enabled', True)), 'show_message_preview': bool(self._rules.get('show_message_preview', True)), 'require_confirmation_sensitive': bool(self._rules.get('require_confirmation_sensitive', True)), 'show_auto_reply_notifications': bool(self._rules.get('show_auto_reply_notifications', True)), 'voice_announce_auto_reply': bool(self._rules.get('voice_announce_auto_reply', False)), 'chat_rules': unique_contacts, 'scheduled_tasks': schedules, 'schedule': self._rules.get('schedule', {'working_hours_only': False, 'start_hour': 9, 'end_hour': 18})}

    def update_whatsapp_settings(self, updates: Dict[str, Any]) -> bool:
        '''Applies bulk or partial updates to WhatsApp configuration settings.'''

        if not isinstance(updates, dict):
            return False
        with self._lock:
            for k, v in updates.items():
                if k == 'global_auto_reply' or k == 'auto_reply_enabled':
                    self._rules['global_auto_reply'] = bool(v)
                    self._rules['auto_reply_enabled'] = bool(v)
                elif k in self._rules or k in DEFAULT_RULES:
                    self._rules[k] = v
            self.save()
            log.info(f'[WA] WhatsApp settings updated: {list(updates.keys())}')
        return True

    def toggle_chat_rule(self, contact_name: str, enabled: bool) -> str:
        '''Toggles active status of an existing contact rule.'''

        if not contact_name:
            return 'Contact name missing'
        with self._lock:
            rule = self.get_chat_rule(contact_name)
            if rule:
                rule['enabled'] = bool(enabled)
                self.save()
                return f'Auto-reply rule {'enabled' if enabled else 'disabled'} for {contact_name}.'
            return self.set_chat_rule(contact_name, mode='auto_reply', enabled=enabled)

    def update_chat_instruction(self, contact_name: str, instruction: str) -> str:
        '''Updates custom instruction for a specific contact.'''

        if not contact_name:
            return 'Contact name missing'
        with self._lock:
            rule = self.get_chat_rule(contact_name)
            if rule:
                rule['instruction'] = instruction.strip()
                self.save()
                return f'Instruction updated for {contact_name}.'
            return self.set_chat_rule(contact_name, mode='auto_reply', enabled=True, instruction=instruction)


_global_rules_manager: Optional[RulesManager] = None
_global_rules_lock = threading.Lock()

def get_rules_manager(file_path=None) -> RulesManager:
    global _global_rules_manager
    with _global_rules_lock:
        if _global_rules_manager is None:
            _global_rules_manager = RulesManager(file_path=file_path)
        return _global_rules_manager

# WARNING: Decompyle incomplete
