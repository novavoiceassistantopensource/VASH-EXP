'''
products/nova/product.py — Nova Product Implementation.
'''

import logging
from products.base import ProductAdapter
from products.nova.config import NOVA_CONFIG
log = logging.getLogger('Products.Nova')

class NovaProduct(ProductAdapter):
    def __init__(self):
        super().__init__(NOVA_CONFIG)

    def on_startup(self, session):
        log.info('🛡️ [NOVA] Product Adapter initialized with Stage 8 Command Deck.')


product = NovaProduct()
