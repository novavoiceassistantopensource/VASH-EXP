'''
core/licensing/capabilities.py — Centralized Feature Capability Engine.
'''

import logging
from typing import (Optional, Dict, Any)
from core.licensing.models import (CapabilitySet, FeatureTier, ProductType)
log = logging.getLogger('Core.Licensing.Capabilities')

class CapabilityRegistry:
    '''Central manager for active runtime capabilities.'''

    _instance: Optional['CapabilityRegistry'] = None
    def __init__(self, capabilities: Optional[CapabilitySet]=None):
        self._capabilities = capabilities or CapabilitySet()

    @classmethod
    def get_instance(cls) -> 'CapabilityRegistry':
        if cls._instance is None:
            cls._instance = CapabilityRegistry()
        return cls._instance

    @classmethod
    def set_active_capabilities(cls, capabilities: CapabilitySet) -> 'CapabilityRegistry':
        cls._instance = CapabilityRegistry(capabilities)
        log.info(f'⚡ Active Capabilities configured: {capabilities.to_dict()}')
        return cls._instance

    def has(self, capability_name: str) -> bool:
        '''Check if active configuration allows a given capability.'''

        return self._capabilities.has(capability_name)

    def require(self, capability_name: str) -> None:
        '''Raise PermissionError if capability is not enabled.'''

        if not self.has(capability_name):
            raise PermissionError(f"Feature '{capability_name}' is not enabled on the current license tier.")

    @property
    def current(self) -> CapabilitySet:
        return self._capabilities


def has_capability(name: str) -> bool:
    return CapabilityRegistry.get_instance().has(name)

