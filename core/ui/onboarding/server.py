"""
core/ui/onboarding/server.py — Python controller and HTTP/WebSocket server for Universal Onboarding.
"""
import os
import json
import logging
import pathlib
import threading
from typing import Optional, Dict, Any, Callable
from http.server import SimpleHTTPRequestHandler, HTTPServer
import socketserver

from products.base import ProductBranding, ProductConfig
from core.licensing.validator import LicenseValidator
from core.licensing.storage import save_license_info
from core.config.env_manager import save_to_windows_env

log = logging.getLogger("Core.UI.Onboarding.Server")

class OnboardingHTTPHandler(SimpleHTTPRequestHandler):
    """Custom HTTP request handler injecting dynamic branding tokens into master HTML."""
    
    branding_dict: Dict[str, Any] = {}
    on_complete_callback: Optional[Callable[[Dict[str, Any]], None]] = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(pathlib.Path(__file__).parent), **kwargs)

    def do_GET(self):
        if self.path in ["/", "/index.html"]:
            html_path = pathlib.Path(__file__).parent / "index.html"
            if html_path.exists():
                with open(html_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # Inject dynamic branding payload
                branding_json = json.dumps(self.branding_dict)
                injected = f"<script>window.PRODUCT_BRANDING = {branding_json};</script>\n</head>"
                content = content.replace("</head>", injected)

                data = content.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/verify_key":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            payload = json.loads(body) if body else {}
            key = payload.get("access_key", "")
            
            res = LicenseValidator.validate_key(key)
            resp_data = json.dumps(res.to_dict()).encode("utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp_data)))
            self.end_headers()
            self.wfile.write(resp_data)
            return

        elif self.path == "/api/complete":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            data = json.loads(body) if body else {}

            log.info(f"✅ Onboarding finished with data: {data}")
            
            # Persist settings
            env_updates = {}
            if data.get("access_key"):
                env_updates["ACCESS_KEY"] = data["access_key"]
            if data.get("user_name"):
                env_updates["USER_NAME"] = data["user_name"]
            if data.get("language"):
                env_updates["LANGUAGE"] = data["language"]
            if data.get("gemini_key"):
                env_updates["GOOGLE_API_KEY"] = data["gemini_key"]
                env_updates["GEMINI_API_KEY"] = data["gemini_key"]
            if data.get("voice_name"):
                env_updates["VOICE_NAME"] = data["voice_name"]

            # Save activation state
            active_prod = OnboardingHTTPHandler.branding_dict.get("id", "mj").upper()
            env_updates[f"{active_prod}_IS_ACTIVATED"] = "1"
            env_updates["IS_ACTIVATED"] = "1"
            save_to_windows_env(env_updates)

            redirect_url = "http://127.0.0.1:5000"
            if OnboardingHTTPHandler.on_complete_callback:
                try:
                    cb_res = OnboardingHTTPHandler.on_complete_callback(data)
                    if cb_res:
                        redirect_url = str(cb_res)
                except Exception as e:
                    log.error(f"Error in onboarding on_complete_callback: {e}")

            resp_data = json.dumps({"status": "success", "redirect_url": redirect_url}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp_data)))
            self.end_headers()
            self.wfile.write(resp_data)
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        pass  # Suppress excessive HTTP logging

class UniversalOnboardingServer:
    """Manages the lifecycle of the Universal Onboarding UI Server."""

    def __init__(self, branding: ProductBranding, port: int = 5050):
        self.branding = branding
        self.port = port
        self.server: Optional[HTTPServer] = None
        self.server_thread: Optional[threading.Thread] = None

    def start(self, on_complete: Optional[Callable[[Dict[str, Any]], None]] = None) -> str:
        OnboardingHTTPHandler.branding_dict = self.branding.to_dict()
        OnboardingHTTPHandler.on_complete_callback = on_complete

        for p in range(self.port, self.port + 20):
            try:
                self.server = HTTPServer(("127.0.0.1", p), OnboardingHTTPHandler)
                self.port = p
                break
            except OSError:
                continue

        if not self.server:
            raise RuntimeError("Failed to bind port for Universal Onboarding Server.")

        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True, name="OnboardingServerThread")
        self.server_thread.start()

        url = f"http://127.0.0.1:{self.port}"
        log.info(f"🚀 Universal Onboarding Server running at {url} for [{self.branding.name}]")
        return url

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        log.info("Universal Onboarding Server stopped.")
