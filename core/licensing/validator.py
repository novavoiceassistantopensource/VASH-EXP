'''
core/licensing/validator.py — Firebase Realtime Database Licensing Validator & Product Discovery.
'''

import os
import json
import time
import socket
import logging
import urllib.request
import urllib.parse
import urllib.error
from typing import List, Optional, Tuple, Dict, Any

from core.licensing.models import (
    ProductType,
    FeatureTier,
    LicenseStatus,
    CapabilitySet,
    ValidationResult,
)
from core.licensing.storage import (
    get_machine_guid,
    sanitize_key,
    save_license_info,
    get_registry_env,
    set_registry_env,
)

_orig_getaddrinfo = socket.getaddrinfo


def _custom_getaddrinfo(*args, **kwargs):
    responses = _orig_getaddrinfo(*args, **kwargs)
    ipv4_responses = [r for r in responses if r[0] == socket.AF_INET]
    if ipv4_responses:
        return ipv4_responses
    return responses


socket.getaddrinfo = _custom_getaddrinfo

log = logging.getLogger('Core.Licensing.Validator')

FIREBASE_DB_URL = (
    os.environ.get('FIREBASE_DB_URL')
    or os.environ.get('ACTIVATION_SERVER_URL')
    or 'https://nova-c7a36-default-rtdb.asia-southeast1.firebasedatabase.app'
).rstrip('/')
ACCESS_KEYS_NODE = os.environ.get('FIREBASE_ACCESS_KEYS_NODE', 'access_keys').strip('/')
APP_BLOCKED_NODE = os.environ.get('FIREBASE_APP_BLOCKED_NODE', 'appisblocked').strip('/')
ADMIN_EMAIL = 'novavoiceassistantopensource@gmail.com'
REQUEST_TIMEOUT = 8.0

_VALIDATION_CACHE: Dict[Tuple[str, str], Tuple[float, ValidationResult]] = {}
CACHE_TTL_ONLINE = 600.0
CACHE_TTL_UNREACHABLE = 5.0
CACHE_TTL_REJECT = 30.0


def _firebase_request(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
    clean_path = path.strip('/')
    url = f'{FIREBASE_DB_URL}/{clean_path}.json'
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    headers = {
        'Content-Type': 'application/json',
        'User-Agent': 'VASH-UniversalAssistant/1.0',
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            raw = resp.read().decode('utf-8')
            return json.loads(raw) if raw and raw != 'null' else None
    except urllib.error.HTTPError as http_err:
        detail = ''
        try:
            detail = http_err.read().decode('utf-8', errors='replace').strip()
        except Exception:
            pass
        raise RuntimeError(f'HTTP {http_err.code} ({http_err.reason}): {detail}') from http_err


def _normalize_product(raw_prod: Any, fallback: ProductType) -> ProductType:
    if isinstance(raw_prod, str) and raw_prod.strip():
        parsed = ProductType.from_str(raw_prod.strip())
        if parsed != ProductType.UNKNOWN:
            return parsed
    return fallback if fallback != ProductType.UNKNOWN else ProductType.MJ


def _build_capabilities(product: ProductType, tier: FeatureTier, raw_features: Any) -> CapabilitySet:
    caps = CapabilitySet.from_tier(tier, product)
    if isinstance(raw_features, dict):
        for feat_name, enabled in raw_features.items():
            caps.enable(str(feat_name), bool(enabled))
    return caps


def _extract_note(record: Optional[Dict[str, Any]], default_msg: str) -> str:
    '''Returns the exact note from Firebase if present, otherwise a fallback message.'''
    if isinstance(record, dict):
        raw_note = record.get('note')
        if isinstance(raw_note, str) and raw_note.strip():
            return raw_note.strip()
    return default_msg


def _is_app_globally_blocked() -> bool:
    '''Checks the root-level appisblocked boolean in Firebase.'''
    try:
        flag = _firebase_request('GET', APP_BLOCKED_NODE)
        return flag is True
    except Exception as exc:
        log.warning(f'Could not check global {APP_BLOCKED_NODE} flag: {exc}')
        return False


def prompt_user_note(result: ValidationResult) -> str:
    '''Formats the note/message to display to the user after login validation.'''
    text = (result.message or '').strip()
    if text:
        print(f'\n[NOTICE] {text}\n')
    return text


class LicenseValidator:
    '''Handles authoritative Firebase Realtime Database validation of access keys.'''

    @classmethod
    def clear_cache(cls):
        _VALIDATION_CACHE.clear()

    @classmethod
    def _get_cached(cls, clean_key: str, prod_str: str) -> Optional[ValidationResult]:
        entry = _VALIDATION_CACHE.get((clean_key, prod_str))
        if not entry:
            return None
        cached_time, res = entry
        if res.valid:
            ttl = CACHE_TTL_ONLINE
        elif res.status == LicenseStatus.UNREACHABLE:
            ttl = CACHE_TTL_UNREACHABLE
        else:
            ttl = CACHE_TTL_REJECT
        if time.time() - cached_time < ttl:
            return res
        return None

    @classmethod
    def _set_cache(cls, clean_key: str, prod_str: str, res: ValidationResult) -> ValidationResult:
        if clean_key:
            _VALIDATION_CACHE[(clean_key, prod_str)] = (time.time(), res)
        return res

    @classmethod
    def validate_key(
        cls,
        access_key: str,
        hint_product: ProductType = ProductType.UNKNOWN,
        force_refresh: bool = False,
    ) -> ValidationResult:
        clean_key = (access_key or '').strip()
        device_id = get_machine_guid()
        fallback_prod = hint_product if hint_product != ProductType.UNKNOWN else ProductType.MJ

        if not clean_key:
            return ValidationResult(
                valid=False,
                product=fallback_prod,
                tier=FeatureTier.STANDARD,
                status=LicenseStatus.UNCONFIGURED,
                message='Access key is empty.',
                device_id=device_id,
            )

        prod_str = hint_product.value.lower() if hint_product != ProductType.UNKNOWN else ''

        # Always check global app block before returning a cached valid session
        if _is_app_globally_blocked():
            set_registry_env(f'{fallback_prod.value.upper()}_IS_ACTIVATED', '0')
            msg = (
                f'Access to the app is currently blocked for all users. '
                f'Please email {ADMIN_EMAIL} with your Access Key and Device ID ({device_id}) for approval.'
            )
            res = ValidationResult(
                valid=False,
                product=fallback_prod,
                tier=FeatureTier.STANDARD,
                status=LicenseStatus.INVALID,
                message=msg,
                access_key=clean_key,
                device_id=device_id,
                features=CapabilitySet(),
            )
            cls._set_cache(clean_key, prod_str, res)
            prompt_user_note(res)
            return res

        if not force_refresh:
            cached = cls._get_cached(clean_key, prod_str)
            if cached:
                return cached

        log.info(f'Validating key [{sanitize_key(clean_key)}] via Firebase...')
        encoded_key = urllib.parse.quote(clean_key, safe='')
        node_path = f'{ACCESS_KEYS_NODE}/{encoded_key}'

        try:
            record = _firebase_request('GET', node_path)
            if not isinstance(record, dict):
                set_registry_env(f'{fallback_prod.value.upper()}_IS_ACTIVATED', '0')
                res = ValidationResult(
                    valid=False,
                    product=fallback_prod,
                    tier=FeatureTier.STANDARD,
                    status=LicenseStatus.INVALID,
                    message=(
                        f'Invalid access key. If you believe this is a mistake, '
                        f'please email {ADMIN_EMAIL}.'
                    ),
                    access_key=clean_key,
                    device_id=device_id,
                    features=CapabilitySet(),
                )
                cls._set_cache(clean_key, prod_str, res)
                prompt_user_note(res)
                return res

            product = _normalize_product(record.get('product'), fallback_prod)
            tier = FeatureTier.from_str(str(record.get('tier') or 'elite'))
            caps = _build_capabilities(product, tier, record.get('features'))

            rec_prod_raw = str(record.get('product') or '').strip().lower()
            if rec_prod_raw and rec_prod_raw != 'all' and hint_product != ProductType.UNKNOWN:
                rec_prod_enum = ProductType.from_str(rec_prod_raw)
                if rec_prod_enum != ProductType.UNKNOWN and rec_prod_enum != hint_product:
                    res = ValidationResult(
                        valid=False,
                        product=hint_product,
                        tier=FeatureTier.STANDARD,
                        status=LicenseStatus.INVALID,
                        message=f'Key belongs to {rec_prod_enum.value.upper()}, not {hint_product.value.upper()}.',
                        access_key=clean_key,
                        device_id=device_id,
                        raw_response=record,
                    )
                    cls._set_cache(clean_key, prod_str, res)
                    prompt_user_note(res)
                    return res

            # Individual key blocked check
            is_blocked = bool(record.get('blocked', False)) or (
                str(record.get('status', '')).lower() == 'blocked'
            )
            if is_blocked:
                set_registry_env(f'{product.value.upper()}_IS_ACTIVATED', '0')
                default_blocked_msg = (
                    f'Your access key has been blocked. '
                    f'Please email {ADMIN_EMAIL} with your key and Device ID ({device_id}) to request approval.'
                )
                note_msg = _extract_note(record, default_blocked_msg)
                if ADMIN_EMAIL not in note_msg:
                    note_msg = f'{note_msg}\nTo request access, email: {ADMIN_EMAIL} (Device ID: {device_id})'
                res = ValidationResult(
                    valid=False,
                    product=product,
                    tier=tier,
                    status=LicenseStatus.INVALID,
                    message=note_msg,
                    access_key=clean_key,
                    device_id=device_id,
                    features=CapabilitySet(),
                    raw_response=record,
                )
                cls._set_cache(clean_key, prod_str, res)
                prompt_user_note(res)
                return res

            is_permanent = bool(record.get('permanent', False))
            is_used = bool(record.get('isused', False))
            bound_device = str(record.get('device_id') or '').strip()
            db_note = _extract_note(record, 'welcome to the app.')

            if is_used and not is_permanent:
                if bound_device and bound_device == device_id:
                    save_license_info(product, clean_key, tier.value)
                    res = ValidationResult(
                        valid=True,
                        product=product,
                        tier=tier,
                        status=LicenseStatus.ACTIVE,
                        message=db_note,
                        access_key=clean_key,
                        device_id=device_id,
                        features=caps,
                        raw_response=record,
                    )
                    cls._set_cache(clean_key, prod_str, res)
                    prompt_user_note(res)
                    return res

                set_registry_env(f'{product.value.upper()}_IS_ACTIVATED', '0')
                res = ValidationResult(
                    valid=False,
                    product=product,
                    tier=tier,
                    status=LicenseStatus.ALREADY_USED,
                    message=(
                        f'This Access Key is already bound to another device and cannot be shared. '
                        f'If you need to reset your device, email {ADMIN_EMAIL} (Device ID: {device_id}).'
                    ),
                    access_key=clean_key,
                    device_id=device_id,
                    features=CapabilitySet(),
                    raw_response=record,
                )
                cls._set_cache(clean_key, prod_str, res)
                prompt_user_note(res)
                return res

            # First-time activation: bind key to this device
            if not is_permanent:
                patch_payload = {'isused': True, 'device_id': device_id}
                _firebase_request('PATCH', node_path, patch_payload)
                record.update(patch_payload)

            save_license_info(product, clean_key, tier.value)
            log.info(
                f'Key [{sanitize_key(clean_key)}] activated via Firebase '
                f'for [{product.value.upper()}] ({tier.value.upper()})'
            )

            res = ValidationResult(
                valid=True,
                product=product,
                tier=tier,
                status=LicenseStatus.ACTIVE,
                message=db_note,
                access_key=clean_key,
                device_id=device_id,
                features=caps,
                raw_response=record,
            )
            cls._set_cache(clean_key, prod_str, res)
            prompt_user_note(res)
            return res

        except Exception as exc:
            log.warning(f'Firebase validation failed for [{sanitize_key(clean_key)}]: {exc}')
            res = ValidationResult(
                valid=False,
                product=fallback_prod,
                tier=FeatureTier.STANDARD,
                status=LicenseStatus.UNREACHABLE,
                message=f'Firebase verification unreachable: {exc}',
                access_key=clean_key,
                device_id=device_id,
            )
            return cls._set_cache(clean_key, prod_str, res)

    @classmethod
    def discover_all_products_detailed(cls) -> List[ValidationResult]:
        device_id = get_machine_guid()
        detailed: List[ValidationResult] = []
        for prod in (ProductType.MJ, ProductType.NOVA, ProductType.ELEVEN):
            prefix = prod.value.upper()
            key = get_registry_env(f'{prefix}_ACCESS_KEY') or os.getenv(f'{prefix}_ACCESS_KEY') or ''
            if not key:
                gen_key = get_registry_env('ACCESS_KEY') or os.getenv('ACCESS_KEY') or ''
                if gen_key and prefix in gen_key.upper():
                    key = gen_key
            if not key:
                try:
                    from core.config.base_config import get_product_profile_path
                    prof_p = get_product_profile_path(prod.value)
                    if prof_p and prof_p.exists():
                        p_data = json.loads(prof_p.read_text(encoding='utf-8'))
                        prof_key = str(p_data.get('access_key', '')).strip()
                        if prof_key and 'YOUR' not in prof_key.upper():
                            key = prof_key
                except Exception:
                    pass
            if not key:
                detailed.append(
                    ValidationResult(
                        valid=False,
                        product=prod,
                        tier=FeatureTier.STANDARD,
                        status=LicenseStatus.UNCONFIGURED,
                        message='No access key configured.',
                        device_id=device_id,
                    )
                )
                continue
            detailed.append(cls.validate_key(key, hint_product=prod))
        return detailed

    @classmethod
    def discover_and_validate_all(cls) -> List[ValidationResult]:
        return [r for r in cls.discover_all_products_detailed() if r.valid]
