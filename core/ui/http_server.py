'''
core/ui/http_server.py — High-performance, silent local HTTP server serving assistant UI assets.
'''

import os
import sys
import socket
import logging
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import pathlib
from typing import Optional
from shared.utils import find_free_port
log = logging.getLogger('Core.UI.HTTPServer')
DISCONNECT_EXCEPTIONS = ConnectionAbortedError, ConnectionResetError, BrokenPipeError, ConnectionRefusedError, TimeoutError, socket.error

class SilentHTTPHandler(SimpleHTTPRequestHandler):
    '''Silent request handler suppressing spammy access logs and client disconnect errors.'''

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def copyfile(self, source, outputfile):
        '''Copies file data while gracefully suppressing client abort/close exceptions.'''

        try:
            super().copyfile(source, outputfile)
            return
        except DISCONNECT_EXCEPTIONS:
            return
        except Exception as e:
            if '10053' in str(e) or '10054' in str(e):
                pass
            else:
                log.debug(f'copyfile exception: {e}')

    def handle_one_request(self):
        '''Handles one HTTP request while cleanly ignoring client socket termination.'''

        try:
            super().handle_one_request()
            return
        except DISCONNECT_EXCEPTIONS:
            self.close_connection = True
        except Exception as e:
            if '10053' in str(e) or '10054' in str(e):
                self.close_connection = True
            else:
                log.debug(f'handle_one_request exception: {e}')


class ResilientThreadingHTTPServer(ThreadingHTTPServer):
    '''Threading HTTPServer that suppresses socket close tracebacks on client disconnect.'''

    def handle_error(self, request, client_address):
        exc_type, exc_val, _ = sys.exc_info()
        if exc_type and issubclass(exc_type, DISCONNECT_EXCEPTIONS):
            return
        if exc_val:
            if '10053' in str(exc_val) or '10054' in str(exc_val):
                return
        log.debug(f'HTTP Server request error from {client_address}: {exc_val}')


class LocalUIServer:
    '''Local HTTP static asset server for PyQt5 WebEngine / Browser.'''

    def __init__(self, web_dir: pathlib.Path, start_port: int=5000):
        self.web_dir = pathlib.Path(web_dir).resolve()
        self.port = find_free_port(start_port)
        self.server = None
        self._thread = None

    def start(self) -> str:
        '''Starts background server thread and returns the hosted URL.'''

        class CustomHandler(SilentHTTPHandler):
            def __init__(handler_self, *args, **kwargs):
                super().__init__(*args, directory=str(self.web_dir), **kwargs)


        self.server = ResilientThreadingHTTPServer(('127.0.0.1', self.port), CustomHandler)
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True, name='HTTPServer')
        self._thread.start()
        url = f'http://127.0.0.1:{self.port}'
        log.info(f'🌐 [HTTP Server] Serving {self.web_dir.name} at {url}')
        return url

    def stop(self):
        if self.server:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass
            self.server = None


