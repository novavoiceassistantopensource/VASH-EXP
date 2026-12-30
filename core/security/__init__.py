'''
core/security package.
'''

from core.security.activation import (is_activated_locally, activate_key, get_machine_guid)
__all__ = ['is_activated_locally', 'activate_key', 'get_machine_guid']
