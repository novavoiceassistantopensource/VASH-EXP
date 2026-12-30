'''
core/licensing — Universal Licensing, Access Key Validation, and Capability Gating.
'''

from core.licensing.models import (ProductType, FeatureTier, LicenseStatus, CapabilitySet, ValidationResult)
from core.licensing.capabilities import CapabilityRegistry, has_capability
from core.licensing.storage import (get_machine_guid, sanitize_key, discover_stored_keys, save_license_info, get_registry_env, set_registry_env)
from core.licensing.validator import LicenseValidator
__all__ = ['ProductType', 'FeatureTier', 'LicenseStatus', 'CapabilitySet', 'ValidationResult', 'CapabilityRegistry', 'has_capability', 'get_machine_guid', 'sanitize_key', 'discover_stored_keys', 'save_license_info', 'get_registry_env', 'set_registry_env', 'LicenseValidator']
