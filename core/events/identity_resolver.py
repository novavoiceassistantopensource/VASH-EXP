"""
core/events/identity_resolver.py — WhatsApp Contact & Chat Identity Resolver.
Distinguishes Display Name, Contact ID, Chat ID, and User Aliases.
Eliminates contact mismatch bugs (e.g., 'Sumit' -> 'Sumit BRC') and handles ambiguity safely.
"""

import os
import re
import json
import logging
import threading
from typing import (Dict, Any, Optional, List, Tuple)
from dataclasses import (dataclass, field, asdict)
from datetime import datetime
from core.config import USER_DATA_DIR, ELEVEN_DIR
log = logging.getLogger('Eleven.Events.Identity')

def _get_contacts_file():
    target_dir = USER_DATA_DIR if USER_DATA_DIR.exists() else ELEVEN_DIR
    return target_dir / 'whatsapp_contacts.json'

def normalize_contact_name(name: str) -> str:
    '''Cleans emojis, brackets, nickname quotes, and decorations from contact name.'''

    if not name:
        return ''
    cleaned = re.sub('[\\(\\[\\{<].*?[\\)\\]\\}>]', '', name)
    cleaned = re.sub('[^\\w\\s]', ' ', cleaned)
    cleaned = re.sub('\\s+', ' ', cleaned).strip().lower()
    return cleaned

def names_fuzzy_match(name1: str, name2: str) -> bool:
    """
    Checks if two names refer to the same person, handling:
    1. Exact match
    2. Maryam vs Mariyam (transliteration / vowel differences)
    3. Decorated names e.g. 'Mariyam' vs 'Mariyam ( Extreme Dobi )'
    4. Distinguishes different multi-word names like 'Sumit BRC' vs 'Sumit Singh'
    """

    if not name1 or not name2:
        return False
    n1 = normalize_contact_name(name1)
    n2 = normalize_contact_name(name2)
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    words1 = n1.split()
    words2 = n2.split()
    def skeleton(s: str) -> str:
        s_clean = re.sub('[aeiouy\\s]', '', s)
        return re.sub('(.)\\1+', '\\1', s_clean)

    if len(words1) == 1 and len(words2) == 1:
        sk1 = skeleton(words1[0])
        sk2 = skeleton(words2[0])
        if sk1 and sk2 and sk1 == sk2:
            return True
    if len(words1) >= 2 and len(words2) >= 2:
        if words1[0] == words2[0] and words1[1] == words2[1]:
            return True
        return False
    return False

@dataclass
class ContactIdentity:
    user_label: str
    resolved_chat_name: str
    chat_id: str
    contact_id: str = ''
    phone: str = ''
    aliases: List[str] = field(default_factory=list)
    source: str = 'whatsapp'
    last_seen: str = ''
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContactIdentity':
        return cls(user_label=data.get('user_label', ''), resolved_chat_name=data.get('resolved_chat_name', data.get('display_name', '')), chat_id=data.get('chat_id', ''), contact_id=data.get('contact_id', ''), phone=data.get('phone', ''), aliases=data.get('aliases', []), source=data.get('source', 'whatsapp'), last_seen=data.get('last_seen', ''))


@dataclass
class ResolutionResult:
    status: str
    identity: Optional[ContactIdentity] = None
    candidates: List[str] = field(default_factory=list)
    message: str = ''

class IdentityResolver:
    '''Thread-safe persistent WhatsApp Contact & Chat Identity Resolver.'''

    def __init__(self, file_path=None):
        self.file_path = file_path or _get_contacts_file()
        self._lock = threading.RLock()
        self._contacts = {}
        self._alias_map = {}
        self._last_mtime = 0.0
        self.load()

    def _check_reload(self):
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
                            self._contacts.clear()
                            self._alias_map.clear()
                            for cid, cdata in data.get('contacts', {}).items():
                                ident = ContactIdentity.from_dict(cdata)
                                self._contacts[cid] = ident
                                for a in ident.aliases:
                                    self._alias_map[a.lower().strip()] = cid
                                if ident.resolved_chat_name:
                                    self._alias_map[ident.resolved_chat_name.lower().strip()] = cid
                                if ident.user_label:
                                    self._alias_map[ident.user_label.lower().strip()] = cid
                            self._last_mtime = os.path.getmtime(str(self.file_path))
                            log.info(f'Loaded {len(self._contacts)} contacts from {self.file_path}')
                except Exception as e:
                    log.warning(f'Failed to load whatsapp_contacts.json: {e}')
            else:
                self._seed_defaults()
            self._sync_rules_contacts()

    def _sync_rules_contacts(self):
        '''Discovers contacts already configured in whatsapp_rules.json.'''

        try:
            rules_path = None
            if self.file_path:
                rules_path = pathlib.Path(self.file_path).parent / 'whatsapp_rules.json'
            if not rules_path or not os.path.exists(str(rules_path)):
                target_dir = USER_DATA_DIR if USER_DATA_DIR.exists() else ELEVEN_DIR
                rules_path = target_dir / 'whatsapp_rules.json'
            if os.path.exists(str(rules_path)):
                with open(str(rules_path), 'r', encoding='utf-8') as f:
                    rdata = json.load(f)
                if isinstance(rdata, dict):
                    if 'chat_rules' in rdata:
                        for rkey, rule in rdata['chat_rules'].items():
                            r_name = rule.get('resolved_chat_name') or rule.get('chat_scope') or ''
                            r_cid = rule.get('chat_id') or ''
                            r_label = rule.get('user_label') or ''
                            r_aliases = rule.get('aliases') or []
                            if not r_name:
                                continue
                            if not r_cid:
                                continue
                            if r_cid not in self._contacts:
                                self.register_or_update_contact(display_name=r_name, chat_id=r_cid, user_label=r_label, aliases=r_aliases)
                        return
                    return
                return
        except Exception as ex:
            log.debug(f'Rules contact sync warning: {ex}')

    def _seed_defaults(self):
        '''Seed starter contacts cache.'''

        with self._lock:
            self._contacts = {}
            self._alias_map = {}
            self.save()

    def save(self):
        with self._lock:
            pass
        try:
            os.makedirs(os.path.dirname(str(self.file_path)), exist_ok=True)
        except Exception as e:
            log.error(f'Failed to save whatsapp_contacts.json: {e}')
        try:
            payload = {'version': '2.0', 'updated_at': datetime.now().isoformat(), 'contacts': {cid: c.to_dict() for cid, c in self._contacts.items()}}
            with open(str(self.file_path), 'w', encoding='utf-8') as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            if os.path.exists(str(self.file_path)):
                self._last_mtime = os.path.getmtime(str(self.file_path))
        except Exception as e:
            log.error(f'Failed to save whatsapp_contacts.json: {e}')

    def resolve_chat(self, user_input: str, allow_create: bool=False) -> ResolutionResult:
        '''
        Intelligent WhatsApp Contact & Chat Identity Resolution with strict priority hierarchy:
        
        1. Exact full name match (resolved_chat_name, user_label, or known alias)
        2. Exact first-name match (e.g. 'Vishal' -> 'Vishal Invigilator' when only 1 contact has first-name 'Vishal')
        3. Normalized name match (case, spaces, punctuation ignored, e.g. 'vishal invigilator' -> 'Vishal Invigilator')
        4. Fuzzy / partial name matching (transliteration skeleton, decorated names, token-subset match)
        5. If exactly ONE strong candidate exists -> select it automatically, auto-link alias, store stable chat_id
        6. If MULTIPLE plausible candidates exist -> ask user which contact they mean (status="ambiguous")
        7. If NO reliable match exists -> do NOT send anything / do not guess; ask for clarification (status="not_found")
        '''

        if not user_input or not user_input.strip():
            return ResolutionResult(status='ambiguous', message='Boss, please specify contact name.')
        self._check_reload()
        raw_query = user_input.strip()
        raw_query_lower = raw_query.lower()
        clean_query = normalize_contact_name(raw_query)
        query_words = clean_query.split()
        with self._lock:
            if clean_query in self._alias_map:
                cid = self._alias_map[clean_query]
                if cid in self._contacts:
                    ident = self._contacts[cid]
                    return ResolutionResult(status='resolved', identity=ident, message=f'Resolved to {ident.resolved_chat_name}')
            if raw_query_lower in self._alias_map:
                cid = self._alias_map[raw_query_lower]
                if cid in self._contacts:
                    ident = self._contacts[cid]
                    return ResolutionResult(status='resolved', identity=ident, message=f'Resolved to {ident.resolved_chat_name}')
            tier1_exact = []
            tier2_first_name = []
            tier3_normalized = []
            tier4_fuzzy_partial = []
            for cid, ident in self._contacts.items():
                disp_raw = ident.resolved_chat_name or ''
                disp_norm = normalize_contact_name(disp_raw)
                disp_words = disp_norm.split()
                label_raw = ident.user_label or ''
                label_norm = normalize_contact_name(label_raw)
                label_words = label_norm.split()
                aliases_norm = [normalize_contact_name(a) for a in ident.aliases]
                aliases_lower = [a.lower().strip() for a in ident.aliases]
                if (not disp_norm or not disp_norm == clean_query) and (not label_norm or not label_norm == clean_query):
                    if clean_query not in aliases_norm:
                        if raw_query_lower in aliases_lower or ident.chat_id.lower() == raw_query_lower:
                            if ident not in tier1_exact:
                                tier1_exact.append(ident)
                            continue
                if len(query_words) == 1:
                    first_match = False
                    if disp_words and disp_words[0] == clean_query:
                        first_match = True
                    elif label_words and label_words[0] == clean_query:
                        first_match = True
                    elif any((a.split()[0] == clean_query for a in aliases_norm if not a.split())):
                        first_match = True
                    if first_match:
                        if ident not in tier2_first_name:
                            tier2_first_name.append(ident)
                        continue
                if len(query_words) > 1:
                    if not all((qw in disp_words for qw in query_words)):
                        if disp_norm:
                            if disp_norm.startswith(clean_query) or clean_query in disp_norm:
                                if ident not in tier3_normalized:
                                    tier3_normalized.append(ident)
                                continue
                                if len(query_words) == 1:
                                    if clean_query in disp_words or clean_query in label_words:
                                        if ident not in tier3_normalized:
                                            tier3_normalized.append(ident)
                                        continue
                if not names_fuzzy_match(disp_raw, raw_query) and (not label_raw or not names_fuzzy_match(label_raw, raw_query)):
                    if any((names_fuzzy_match(a, raw_query) for a in ident.aliases)):
                        if ident not in tier4_fuzzy_partial:
                            tier4_fuzzy_partial.append(ident)
                        continue
                if not len(clean_query) >= 4:
                    continue
                if not any((w.startswith(clean_query) for w in disp_words)):
                    continue
                if ident not in tier4_fuzzy_partial:
                    tier4_fuzzy_partial.append(ident)
                continue
            candidates = []
            if tier1_exact:
                candidates = tier1_exact
            elif tier2_first_name:
                candidates = tier2_first_name
            elif tier3_normalized:
                candidates = tier3_normalized
            elif tier4_fuzzy_partial:
                candidates = tier4_fuzzy_partial
            unique_candidates = []
            seen_cids = set()
            for c in candidates:
                if c.chat_id not in seen_cids:
                    unique_candidates.append(c)
                    seen_cids.add(c.chat_id)
            if len(unique_candidates) == 1:
                ident = unique_candidates[0]
                self.link_alias(clean_query, ident.resolved_chat_name, chat_id=ident.chat_id)
                if not ident.user_label or ident.user_label.lower() == ident.resolved_chat_name.lower():
                    ident.user_label = raw_query.title()
                self.save()
                return ResolutionResult(status='resolved', identity=ident, message=f"Resolved '{raw_query}' to {ident.resolved_chat_name}")
            if len(unique_candidates) > 1:
                candidate_names = list(dict.fromkeys((c.resolved_chat_name for c in unique_candidates)))
                if len(candidate_names) == 1:
                    ident = unique_candidates[0]
                    return ResolutionResult(status='resolved', identity=ident, message=f'Resolved to {ident.resolved_chat_name}')
                options_str = ' or '.join(candidate_names)
                return ResolutionResult(status='ambiguous', candidates=candidate_names, message=f'Boss, which {raw_query} — {options_str}?')
            if allow_create:
                slug = re.sub('[^a-zA-Z0-9_]+', '_', clean_query).strip('_')
                new_chat_id = f'c_{slug}'
                new_ident = ContactIdentity(user_label=raw_query.title(), resolved_chat_name=raw_query.title(), chat_id=new_chat_id, aliases=[clean_query, raw_query.title().lower()])
                self._contacts[new_chat_id] = new_ident
                self._alias_map[clean_query] = new_chat_id
                self.save()
                return ResolutionResult(status='resolved', identity=new_ident, message=f'Registered {new_ident.resolved_chat_name}')
        return ResolutionResult(status='not_found', candidates=[], message=f"Boss, mujhe '{raw_query}' naam se koi WhatsApp contact nahi mila. Please contact ka pura naam bataiye.")

    def register_contact(self, display_name: str, chat_id: str='', phone: str='', user_label: str='', aliases: Optional[List[str]]=None) -> ContactIdentity:
        '''Alias for register_or_update_contact.'''

        return self.register_or_update_contact(display_name=display_name, chat_id=chat_id, phone=phone, user_label=user_label, aliases=aliases)

    def has_contact(self, query: str) -> bool:
        '''Checks if a contact or alias exists in registry.'''

        if not query:
            return False
        clean_q = query.strip().lower()
        self._check_reload()
        with self._lock:
            if clean_q in self._alias_map:
                return True
            for ident in self._contacts.values():
                if ident.resolved_chat_name.lower() == clean_q or ident.user_label.lower() == clean_q:
                    return True
                if clean_q not in [a.lower() for a in ident.aliases]:
                    continue
                return True
        return False

    def register_or_update_contact(self, display_name: str, chat_id: str='', phone: str='', user_label: str='', aliases: Optional[List[str]]=None) -> ContactIdentity:
        '''Registers a known contact from incoming notifications or UI.'''

        self._check_reload()
        clean_disp = display_name.strip()
        if not clean_disp:
            raise ValueError('display_name cannot be empty')
        clean_slug = re.sub('[^a-zA-Z0-9_]+', '_', clean_disp.lower()).strip('_')
        target_chat_id = chat_id.strip() if chat_id else f'c_{clean_slug}'
        with self._lock:
            existing = self._contacts.get(target_chat_id)
            all_aliases = list(aliases) if aliases else []
            all_aliases.append(clean_disp.lower())
            if user_label:
                all_aliases.append(user_label.lower())
            if existing:
                existing.resolved_chat_name = clean_disp
                if user_label:
                    existing.user_label = user_label
                if phone:
                    existing.phone = phone
                for a in all_aliases:
                    if a and a not in existing.aliases:
                        existing.aliases.append(a)
                    self._alias_map[a.lower()] = target_chat_id
                existing.last_seen = datetime.now().isoformat()
                self.save()
                return existing
            new_ident = ContactIdentity(user_label=user_label or clean_disp, resolved_chat_name=clean_disp, chat_id=target_chat_id, phone=phone, aliases=list(set(all_aliases)), last_seen=datetime.now().isoformat())
            self._contacts[target_chat_id] = new_ident
            for a in new_ident.aliases:
                self._alias_map[a.lower()] = target_chat_id
            self.save()
            return new_ident

    def link_alias(self, alias: str, resolved_chat_name: str, chat_id: str=''):
        """Explicitly maps an alias like 'Sumit' -> 'Sumit BRC'."""

        self._check_reload()
        clean_alias = alias.strip().lower()
        clean_name = resolved_chat_name.strip()
        with self._lock:
            target_ident = None
            if chat_id and chat_id in self._contacts:
                target_ident = self._contacts[chat_id]
            else:
                for cid, ident in self._contacts.items():
                    if ident.resolved_chat_name.lower() != clean_name.lower():
                        continue
                    target_ident = ident
                    break
            if not target_ident:
                target_ident = self.register_or_update_contact(clean_name, chat_id=chat_id, user_label=alias.title())
            if clean_alias not in target_ident.aliases:
                target_ident.aliases.append(clean_alias)
            self._alias_map[clean_alias] = target_ident.chat_id
            self.save()
            log.info(f"🔗 Linked alias '{clean_alias}' -> '{target_ident.resolved_chat_name}' (chat_id={target_ident.chat_id})")

    def match_incoming_event(self, sender_display_name: str, chat_id: str='') -> Optional[ContactIdentity]:
        """
        Matches an incoming WhatsApp notification sender to a known ContactIdentity.
        Prioritizes:
        1. Exact chat_id
        2. Exact display name / alias map
        3. Normalized primary name & fuzzy transliteration (e.g. 'Mariyam ( Extreme...)' -> 'Maryam' / 'Mariyam')
        4. Word prefix / token match
        """

        if not sender_display_name and not chat_id:
            return
        self._check_reload()
        raw_sender = sender_display_name.strip()
        clean_sender = raw_sender.lower()
        norm_sender = normalize_contact_name(raw_sender)
        first_token = norm_sender.split()[0] if norm_sender.split() else clean_sender
        with self._lock:
            if chat_id and chat_id in self._contacts:
                return self._contacts[chat_id]
            if clean_sender in self._alias_map:
                cid = self._alias_map[clean_sender]
                if cid in self._contacts:
                    return self._contacts[cid]
            if len(norm_sender.split()) == 1 and first_token in self._alias_map:
                cid = self._alias_map[first_token]
                if cid in self._contacts:
                    return self._contacts[cid]
            for cid, ident in self._contacts.items():
                target_names = [clean_sender, norm_sender]
                if len(norm_sender.split()) == 1:
                    target_names.append(first_token)
                if ident.resolved_chat_name.lower().strip() not in target_names:
                    continue
                ident
                return
            clean_alnum = ''.join((c for c in clean_sender if c.isalnum()))
            for cid, ident in self._contacts.items():
                disp_alnum = ''.join((c for c in ident.resolved_chat_name.lower() if c.isalnum()))
                if not clean_alnum:
                    continue
                if not disp_alnum:
                    continue
                if clean_alnum != disp_alnum:
                    continue
                ident
                return
            for cid, ident in self._contacts.items():
                check_targets = [ident.resolved_chat_name, ident.user_label] + ident.aliases
                for target in check_targets:
                    if not names_fuzzy_match(target, raw_sender):
                        continue
                    if clean_sender not in ident.aliases:
                        ident.aliases.append(clean_sender)
                        self._alias_map[clean_sender] = cid
                        self.save()
                    ident
                    return
            return self.register_or_update_contact(sender_display_name, chat_id=chat_id)

    def get_all_contacts(self) -> List[Dict[str, Any]]:
        self._check_reload()
        with self._lock:
            pass
        return [c.to_dict() for c in self._contacts.values()]


_global_identity_resolver: Optional[IdentityResolver] = None
_global_identity_lock = threading.Lock()

def get_identity_resolver(file_path=None) -> IdentityResolver:
    global _global_identity_resolver
    with _global_identity_lock:
        if _global_identity_resolver is None:
            _global_identity_resolver = IdentityResolver(file_path=file_path)
        return _global_identity_resolver

# WARNING: Decompyle incomplete
