'''
products package root.
'''

from products.base import ProductConfig, ProductAdapter
from products.mj import MJProduct, MJ_CONFIG
from products.nova import NovaProduct, NOVA_CONFIG
from products.eleven import ElevenProduct, ELEVEN_CONFIG
PRODUCT_REGISTRY = {'mj': MJ_CONFIG, 'nova': NOVA_CONFIG, 'eleven': ELEVEN_CONFIG}
__all__ = ['ProductConfig', 'ProductAdapter', 'MJProduct', 'MJ_CONFIG', 'NovaProduct', 'NOVA_CONFIG', 'ElevenProduct', 'ELEVEN_CONFIG', 'PRODUCT_REGISTRY']
