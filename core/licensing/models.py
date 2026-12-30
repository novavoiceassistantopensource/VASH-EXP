'''
core/licensing/models.py — Data models for Universal Licensing, Tiers, and Capabilities.
'''

from dataclasses import dataclass, field
from enum import Enum
from typing import (Dict, Any, Optional, Set, List)
import time

class ProductType(str, Enum):
    MJ = 'mj'
    NOVA = 'nova'
    ELEVEN = 'eleven'
    UNKNOWN = 'unknown'
    @classmethod
    def from_str(cls, val: str) -> 'ProductType':
        v = (val or '').strip().lower()
        if 'eleven' in v:
            return cls.ELEVEN
        if 'nova' in v:
            return cls.NOVA
        if 'mj' in v:
            return cls.MJ
        return cls.UNKNOWN


class FeatureTier(str, Enum):
    STANDARD = 'standard'
    BASE = 'base'
    ADVANCED = 'advanced'
    ELITE = 'elite'
    @classmethod
    def from_str(cls, val: str) -> 'FeatureTier':
        v = (val or '').strip().lower()
        if 'elite' in v:
            return cls.ELITE
        if 'advanced' in v:
            return cls.ADVANCED
        if 'base' in v:
            return cls.BASE
        return cls.STANDARD


class LicenseStatus(str, Enum):
    ACTIVE = 'active'
    EXPIRED = 'expired'
    INVALID = 'invalid'
    ALREADY_USED = 'already_used'
    UNREACHABLE = 'unreachable'
    UNCONFIGURED = 'unconfigured'

@dataclass
class CapabilitySet:
    '''Encapsulates resolved feature permissions for an assistant instance.'''

    voice_streaming: bool = True
    core_tools: bool = True
    automation: bool = True
    screen_awareness: bool = False
    character: bool = False
    advanced_tools: bool = False
    multi_model: bool = False
    custom_macros: bool = False
    custom_flags: Dict[str, bool] = field(default_factory=dict)
    def has(self, capability_name: str) -> bool:
        '''Check if a specific capability is enabled.'''

        cap = capability_name.strip().lower()
        if hasattr(self, cap):
            return bool(getattr(self, cap))
        return self.custom_flags.get(cap, False)

    def enable(self, capability_name: str, enabled: bool=True) -> None:
        '''Enable or disable a capability flag.'''

        cap = capability_name.strip().lower()
        if hasattr(self, cap):
            setattr(self, cap, enabled)
            return
        self.custom_flags[cap] = enabled

    def to_dict(self) -> Dict[str, bool]:
        res = {'voice_streaming': self.voice_streaming, 'core_tools': self.core_tools, 'automation': self.automation, 'screen_awareness': self.screen_awareness, 'character': self.character, 'advanced_tools': self.advanced_tools, 'multi_model': self.multi_model, 'custom_macros': self.custom_macros}
        res.update(self.custom_flags)
        return res

    @classmethod
    def from_tier(cls, tier: FeatureTier, product: ProductType) -> 'CapabilitySet':
        '''Generate baseline capabilities based on tier and product.'''

        caps = cls()
        if product == ProductType.ELEVEN:
            caps.character = True
        if tier in (FeatureTier.ADVANCED, FeatureTier.ELITE):
            caps.screen_awareness = True
            caps.advanced_tools = True
            caps.multi_model = True
            caps.custom_macros = True
            return caps
        if tier == FeatureTier.BASE:
            caps.advanced_tools = True
            caps.screen_awareness = False
        return caps


@dataclass
class ValidationResult:
    '''Result of a licensing server validation request.'''

    valid: bool
    product: ProductType
    tier: FeatureTier
    status: LicenseStatus
    message: str
    access_key: str = ''
    device_id: str = ''
    expiry: Optional[str] = None
    features: CapabilitySet = field(default_factory=CapabilitySet)
    raw_response: Dict[str, Any] = field(default_factory=dict)
    validated_at: float = field(default_factory=time.time)
    def to_dict(self) -> Dict[str, Any]:
        return {'valid': self.valid, 'product': self.product.value, 'tier': self.tier.value, 'status': self.status.value, 'message': self.message, 'access_key': self.access_key[:4] + '***' if self.access_key else '', 'device_id': self.device_id, 'expiry': self.expiry, 'features': self.features.to_dict(), 'validated_at': self.validated_at}


