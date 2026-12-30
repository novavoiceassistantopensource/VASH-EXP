'''
core/ui/launcher/server.py — Python controller and HTTP server for the Universal Launcher UI.
'''

import os
import json
import logging
import pathlib
import threading
from typing import (Optional, Dict, Any, Callable, List)
from http.server import SimpleHTTPRequestHandler, HTTPServer
from core.licensing.models import ValidationResult
from core.licensing.validator import LicenseValidator
log = logging.getLogger('Core.UI.Launcher.Server')

class LauncherHTTPHandler(SimpleHTTPRequestHandler):
    available_products: List[Dict[str, Any]] = []
    on_select_callback: Optional[Callable[[str], None]] = None
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(pathlib.Path(__file__).parent), **kwargs)
    def do_GET(self):
        base_path = self.path.split('?')[0]
        if base_path in ('/', '/index.html'):
            html_path = pathlib.Path(__file__).parent / 'index.html'
            if html_path.exists():
                with open(html_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                from core.config import is_custom_edition
                payload_json = json.dumps(self.available_products)
                is_custom_js = 'true' if is_custom_edition() else 'false'
                injected = f'<script>window.AVAILABLE_PRODUCTS = {payload_json};\nwindow.IS_CUSTOM_EDITION = {is_custom_js};</script>\n</head>'
                content = content.replace('</head>', injected)
                data = content.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        return super().do_GET()

    def do_POST(self):
        if self.path == '/api/select_product':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length).decode('utf-8')
            payload = json.loads(body) if body else {}
            selected_product = payload.get('product', 'mj')
            log.info(f'⚡ User selected assistant: [{selected_product.upper()}]')
            prod_info = next((p for p in LauncherHTTPHandler.available_products if p.get('product') == selected_product), None)
            if prod_info and not prod_info.get('allowed', True):
                err_msg = prod_info.get('message') or 'This assistant cannot be started because its key is already used on another device.'
                log.warning(f'⛔ Blocked attempt to start disallowed assistant [{selected_product.upper()}]: {err_msg}')
                resp_data = json.dumps({'status': 'error', 'error_type': prod_info.get('status', 'already_used'), 'message': err_msg, 'product': selected_product}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(resp_data)))
                self.end_headers()
                self.wfile.write(resp_data)
                return
            redirect_url = 'http://127.0.0.1:5000'
            if LauncherHTTPHandler.on_select_callback:
                try:
                    cb_res = LauncherHTTPHandler.on_select_callback(selected_product)
                    if cb_res:
                        redirect_url = str(cb_res)
                except Exception as e:
                    log.error(f'Error starting selected assistant: {e}')
                    resp_data = json.dumps({'status': 'error', 'error_type': 'startup_failed', 'message': str(e), 'product': selected_product}).encode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(resp_data)))
                    self.end_headers()
                    self.wfile.write(resp_data)
            resp_data = json.dumps({'status': 'ok', 'selected': selected_product, 'redirect_url': redirect_url}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(resp_data)))
            self.end_headers()
            self.wfile.write(resp_data)
            return
        if self.path == '/api/verify_key':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length).decode('utf-8')
            payload = json.loads(body) if body else {}
            key = payload.get('access_key', '')
            res = LicenseValidator.validate_key(key)
            result_dict = res.to_dict()
            if res.valid:
                prod_name = res.product.value
                existing = next((p for p in LauncherHTTPHandler.available_products if p.get('product') == prod_name), None)
                if existing:
                    existing['valid'] = True
                    existing['allowed'] = True
                    existing['status'] = 'active'
                    existing['tier'] = res.tier.value.upper()
                    existing['message'] = ''
                else:
                    LauncherHTTPHandler.available_products.append({'product': prod_name, 'name': prod_name.upper(), 'tier': res.tier.value.upper(), 'tagline': 'Activated Assistant', 'valid': True, 'allowed': True, 'status': 'active', 'message': ''})
                redirect_url = 'http://127.0.0.1:5000'
                if LauncherHTTPHandler.on_select_callback:
                    try:
                        cb_res = LauncherHTTPHandler.on_select_callback(prod_name)
                        if cb_res:
                            redirect_url = str(cb_res)
                    except Exception as e:
                        log.error(f'Error initializing assistant after key verification: {e}')
                result_dict['redirect_url'] = redirect_url
                result_dict['product'] = prod_name
                result_dict['tier'] = res.tier.value
            resp_data = json.dumps(result_dict).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(resp_data)))
            self.end_headers()
            self.wfile.write(resp_data)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        pass


class UniversalLauncherServer:
    '''Manages the lifecycle of the Universal Launcher UI Server.'''

    def __init__(self, products: List[ValidationResult], port: int=8080):
        self.products = products
        self.port = port
        self.server = None
        self.server_thread = None

    def start(self, on_select: Optional[Callable[[str], None]]=None) -> str:
        from core.licensing.models import LicenseStatus, ProductType
        prod_list = []
        for v in self.products:
            prod_name = v.product.value
            tagline = 'Autonomous AI Assistant'
            if v.product == ProductType.ELEVEN:
                tagline = 'Autonomous AI Companion & Avatar'
            elif v.product == ProductType.NOVA:
                tagline = 'Autonomous AI Command Core'
            elif v.product == ProductType.MJ:
                tagline = 'Ultra-Fast Multimodal Assistant'
            prod_list.append({'product': prod_name, 'name': prod_name.upper(), 'tier': v.tier.value.upper(), 'tagline': tagline, 'valid': v.valid, 'allowed': v.valid, 'status': v.status.value, 'is_already_used': v.status == LicenseStatus.ALREADY_USED, 'message': v.message if not v.valid else ''})
            continue
        LauncherHTTPHandler.available_products = prod_list
        LauncherHTTPHandler.on_select_callback = on_select
        for p in range(self.port, self.port + 20):
            try:
                self.server = HTTPServer(('127.0.0.1', p), LauncherHTTPHandler)
                self.port = p
                break
            except OSError:
                continue
        if not self.server:
            raise RuntimeError('Failed to bind port for Universal Launcher Server.')
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True, name='LauncherServerThread')
        self.server_thread.start()
        url = f'http://127.0.0.1:{self.port}'
        log.info(f'🚀 Universal Launcher UI running at {url}')
        return url

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        log.info('Universal Launcher Server stopped.')


