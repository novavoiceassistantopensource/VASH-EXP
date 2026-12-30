'''
core/tools/base.py — Base Tool interface and Tool Metadata definitions.
'''

from dataclasses import dataclass
from typing import (Optional, Any, Dict, Callable)

@dataclass
class ToolMeta:
    key: str
    match_type: str
    module_name: str
    requires_query: bool = True
    is_silent: bool = False
    description: str = ''
    product: Optional[str] = None

class BaseTool:
    '''Base class for all tools in the platform.'''

    name: str = ''
    description: str = ''
    is_silent: bool = False
    def execute(self, query: str='', **kwargs) -> Any:
        raise NotImplementedError('Subclasses must implement execute()')


