'''
products/mj/product.py — MJ Product Implementation.
'''

import os
import pathlib
import logging
from products.base import ProductAdapter
from products.mj.config import MJ_CONFIG
log = logging.getLogger('Products.MJ')

class MJProduct(ProductAdapter):
    def __init__(self):
        super().__init__(MJ_CONFIG)

    def on_startup(self, session):
        log.info('❤️ [MJ] Product Adapter initialized with Glassmorphism Dashboard.')


product = MJProduct()
