"""
launcher/main.py — Master Universal Assistant Application Runtime and Lifecycle Coordinator.
"""

import os
import sys
import time
import argparse
import asyncio
import threading
import logging
import pathlib
from typing import Optional, Tuple, List, Dict, Any

# Ensure workspace root is in sys.path
_ROOT = pathlib.Path(__file__).parent.parent.resolve()
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from core.logging.logger import configure_logging, StartupMetrics
from core.licensing.models import ProductType, FeatureTier, ValidationResult, LicenseStatus
from core.licensing.capabilities import CapabilityRegistry
from core.licensing.validator import LicenseValidator
from core.licensing.storage import get_registry_env, set_registry_env
from core.ui.launcher.server import UniversalLauncherServer
from launcher.product_loader import load_product
from core.routing.orchestrator import PlatformOrchestrator
from core.ui.http_server import LocalUIServer
from core.ui.base_window import BaseAssistantWindow, launch_browser_fallback, _HAVE_PYQT

log = logging.getLogger("Universal.Launcher")

def parse_args():
    parser = argparse.ArgumentParser(description="VASH — Universal Voice Assistant Platform")
    parser.add_argument("--product", "-p", choices=["mj", "nova", "eleven", "auto"], default="auto", help="Target assistant product (default: auto-detect)")
    parser.add_argument("--custom", action="store_true", help="Launch in Custom Edition mode")
    parser.add_argument("--headless", action="store_true", help="Run in headless backend-only mode")
    parser.add_argument("--headless-test", action="store_true", help="Initialize and verify startup without blocking")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket bridge port")
    parser.add_argument("--http-port", type=int, default=5000, help="HTTP UI asset server port")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    return parser.parse_args()

class AssistantRuntimeManager:
    """Manages dynamic product switching, HTTP static serving, and backend orchestration."""

    def __init__(self, args):
        self.args = args
        self.http_server: Optional[LocalUIServer] = None
        self.orchestrator: Optional[PlatformOrchestrator] = None
        self.backend_thread: Optional[threading.Thread] = None
        self.active_product: Optional[str] = None
        self.active_config: Optional[Any] = None
        self.hosted_ui_url: Optional[str] = None
        self.lock = threading.Lock()

    @staticmethod
    def _free_ports(ports):
        try:
            import psutil
            cur_pid = os.getpid()
            for p in psutil.process_iter(['pid', 'name']):
                try:
                    if p.info['pid'] == cur_pid:
                        continue
                    for conn in p.connections(kind='inet'):
                        if conn.laddr.port in ports:
                            log.info(f"Freeing port {conn.laddr.port} by terminating PID {p.info['pid']} ({p.info['name']})...")
                            p.terminate()
                            p.wait(timeout=1.0)
                            break
                except Exception:
                    pass
        except Exception as e:
            log.debug(f"Port freeing note: {e}")

    def start_product(self, product_name: str) -> str:
        """Loads the selected product variant, starts its HTTP UI server and background backend."""
        with self.lock:
            # Authoritative pre-flight licensing check: NEVER start if key is already used or invalid!
            clean_name = product_name.strip().lower()
            key = get_registry_env(f"{clean_name.upper()}_ACCESS_KEY") or os.getenv(f"{clean_name.upper()}_ACCESS_KEY") or ""
            if not key:
                try:
                    from core.config.base_config import get_product_profile_path
                    import json
                    prof_p = get_product_profile_path(clean_name)
                    if prof_p and prof_p.exists():
                        p_data = json.loads(prof_p.read_text(encoding="utf-8"))
                        key = str(p_data.get("access_key", "")).strip()
                except Exception:
                    pass
            val_result = LicenseValidator.validate_key(key, hint_product=ProductType.from_str(clean_name))
            if not val_result.valid:
                if val_result.status == LicenseStatus.ALREADY_USED:
                    err_msg = f"⛔ Access Key for [{clean_name.upper()}] is already used on another device."
                else:
                    err_msg = f"⛔ Invalid access key for [{clean_name.upper()}]: {val_result.message}"
                log.error(err_msg)
                raise PermissionError(err_msg)

            if self.active_product == clean_name and self.hosted_ui_url:
                return self.hosted_ui_url

            self.stop_current_product()

            log.info(f"🌟 Initializing Assistant: [{clean_name.upper()}]...")
            self.active_product = clean_name
            set_registry_env("ACTIVE_PRODUCT", clean_name)
            set_registry_env("AGENT_NAME", clean_name.capitalize())
            from core.context.session_context import reset_session
            reset_session()

            config, adapter, ui_dir = load_product(clean_name)
            self.active_config = config
            StartupMetrics.mark("PRODUCT_LOADED", f"{config.display_name}")

            CapabilityRegistry.set_active_capabilities(val_result.features)

            # Free target ports before starting local HTTP and WS servers
            ws_port = getattr(self.args, "port", 8765) or 8765
            http_port = getattr(self.args, "http_port", 47920) or 47920
            self._free_ports([ws_port, http_port])

            # Start HTTP UI server for this product
            self.http_server = LocalUIServer(web_dir=ui_dir, start_port=http_port)
            base_url = self.http_server.start()
            self.hosted_ui_url = f"{base_url}/?port={ws_port}"
            StartupMetrics.mark("HTTP_SERVER_READY", self.hosted_ui_url)

            # Start Backend Platform Orchestrator
            self.orchestrator = PlatformOrchestrator(product_config=config)

            def _run_backend():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    loop.run_until_complete(self.orchestrator.run())
                except Exception as e:
                    log.error(f"Backend orchestrator error: {e}")

            self.backend_thread = threading.Thread(target=_run_backend, daemon=True, name=f"BackendThread-{product_name}")
            self.backend_thread.start()
            StartupMetrics.mark("ORCHESTRATOR_STARTED", f"Backend running for {config.display_name}")

            # Start Full-Screen Laptop Desktop Edge Glow Overlay
            if not getattr(self.args, "headless", False) and not getattr(self.args, "headless_test", False):
                try:
                    from core.ui.desktop_edge_glow import launch_desktop_glow_process
                    self.glow_process = launch_desktop_glow_process(ws_port)
                except Exception as glow_err:
                    log.warning(f"Could not start desktop edge glow: {glow_err}")

            log.info(f"🚀 Assistant [{config.display_name}] is live at {self.hosted_ui_url}")
            return self.hosted_ui_url

    def stop_current_product(self):
        if getattr(self, "glow_process", None):
            try:
                self.glow_process.terminate()
                self.glow_process.kill()
            except Exception:
                pass
            self.glow_process = None
        if self.orchestrator:
            try:
                self.orchestrator.stop()
            except Exception:
                pass
            self.orchestrator = None
        if self.http_server:
            try:
                self.http_server.stop()
            except Exception:
                pass
            self.http_server = None
        self.hosted_ui_url = None

def show_window_or_fallback(url: str, title: str, width: int = 1280, height: int = 768, icon_path: Optional[str] = None):
    """Display PyQt5 window if available, otherwise open in browser app mode."""
    if _HAVE_PYQT:
        try:
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance()
            if app is None:
                app = QApplication(sys.argv)

            window = BaseAssistantWindow(
                url=url,
                title=title,
                width=width,
                height=height,
                icon_path=icon_path if (icon_path and os.path.exists(icon_path)) else None
            )
            window.showMaximized()
            app.exec_()
            return
        except Exception as e:
            log.warning(f"PyQt5 window launch failed ({e}). Falling back to browser app mode.")

    launch_browser_fallback(url=url, title=title, width=width, height=height)

def main():
    StartupMetrics.mark("INIT", "Starting Universal Assistant Platform")
    args = parse_args()

    log_level = getattr(logging, args.log_level.upper(), logging.INFO)
    from core.config import get_user_data_dir
    log_file_path = str(get_user_data_dir("VASH") / "universal_assistant.log")
    configure_logging(level=log_level, log_file=log_file_path)
    
    if args.custom:
        os.environ["VASH_CUSTOM_EDITION"] = "1"
        
    from core.config import is_custom_edition, sync_profile_to_env, sync_registry_to_env
    # Auto-sync persistent customer profiles to environment on launch
    for p_name in ["eleven", "mj", "nova"]:
        sync_profile_to_env(p_name)
    sync_registry_to_env()

    edition_label = "Custom Edition" if is_custom_edition() else "Standard Edition"
    log.info(f"🌟 Initializing VASH Universal AI Platform ({edition_label})...")

    runtime_mgr = AssistantRuntimeManager(args)

    # 1. Developer / CLI Override (e.g. python run.py --product eleven / mj / nova)
    if args.product and args.product != "auto":
        target_product = args.product.lower()
        key = get_registry_env(f"{target_product.upper()}_ACCESS_KEY") or os.getenv(f"{target_product.upper()}_ACCESS_KEY") or ""
        if not key:
            try:
                from core.config.base_config import get_product_profile_path
                import json
                prof_p = get_product_profile_path(target_product)
                if prof_p and prof_p.exists():
                    p_data = json.loads(prof_p.read_text(encoding="utf-8"))
                    key = str(p_data.get("access_key", "")).strip()
            except Exception:
                pass
        val = LicenseValidator.validate_key(key, hint_product=ProductType.from_str(target_product))
        if not val.valid:
            if val.status == LicenseStatus.ALREADY_USED:
                log.error(f"❌ CANNOT START [{target_product.upper()}]: Access key is already used on another device!")
            else:
                log.error(f"❌ CANNOT START [{target_product.upper()}]: License is invalid ({val.message})")

            if args.headless_test or args.headless:
                return 1

            # Launch activation UI for this product
            launcher_srv = UniversalLauncherServer([val])
            launcher_url = launcher_srv.start()
            show_window_or_fallback(
                url=f"{launcher_url}/?mode=setup&product={target_product}",
                title=f"{target_product.upper()} — Activation Required",
                width=540,
                height=620,
                icon_path=str(_ROOT / "products" / target_product / "logo.ico") if os.path.exists(str(_ROOT / "products" / target_product / "logo.ico")) else None
            )
            return 1

        hosted_url = runtime_mgr.start_product(target_product)
        config = runtime_mgr.active_config
        icon_path = str(_ROOT / "products" / target_product / config.icon_filename)

        if args.headless_test:
            time.sleep(1.0)
            log.info(f"✅ Headless verification succeeded for [{config.display_name}].")
            return 0

        if args.headless:
            try:
                while True:
                    time.sleep(1.0)
            except KeyboardInterrupt:
                pass
            return 0

        show_window_or_fallback(
            url=hosted_url,
            title=config.window_title,
            width=config.default_width,
            height=config.default_height,
            icon_path=icon_path
        )
        return 0

    # 2. Automated Multi-Key Discovery & Validation
    log.info("🔍 Discovering activated assistant licenses...")
    all_products_detailed = LicenseValidator.discover_all_products_detailed()
    valid_products = [p for p in all_products_detailed if p.valid]

    # Show valid products and any products that have issues (e.g. ALREADY_USED)
    display_products = [p for p in all_products_detailed if p.valid or p.status == LicenseStatus.ALREADY_USED]
    if not display_products:
        display_products = all_products_detailed

    # Create launcher server for selection & in-app activation
    launcher_srv = UniversalLauncherServer(display_products)

    def _on_select(chosen_product: str) -> str:
        return runtime_mgr.start_product(chosen_product)

    launcher_url = launcher_srv.start(on_select=_on_select)

    # Route according to available licenses:
    if len(valid_products) == 0:
        # Case A: 0 Valid Keys -> Direct Activation Screen (Setup Mode)
        log.info("🔑 0 active licenses found. Launching Direct Activation UI...")
        initial_url = f"{launcher_url}/?mode=setup"
        title = "VASH — Activation Required"
        width = 540
        height = 620
        vash_icon = str(_ROOT / "assets" / "vash_logo.ico")
        icon_path = vash_icon if os.path.exists(vash_icon) else None

    elif len(valid_products) == 1 and not any(p.status == LicenseStatus.ALREADY_USED for p in all_products_detailed):
        # Case B: Exactly 1 Valid Key (and no other assistant has already_used issue) -> Direct Launch
        initial_product = valid_products[0].product.value
        log.info(f"⚡ Single active assistant detected: [{initial_product.upper()}]. Launching directly...")
        initial_url = runtime_mgr.start_product(initial_product)
        config = runtime_mgr.active_config
        title = config.window_title
        width = config.default_width
        height = config.default_height
        icon_path = str(_ROOT / "products" / initial_product / config.icon_filename)

    else:
        # Case C: Multiple Assistants or Issues Present -> Universal Selection Dashboard
        log.info(f"🌟 Assistants available (Active: {len(valid_products)}). Launching Selection Dashboard...")
        initial_url = launcher_url
        title = "VASH — Select Assistant"
        width = 580
        height = 680
        vash_icon = str(_ROOT / "assets" / "vash_logo.ico")
        icon_path = vash_icon if os.path.exists(vash_icon) else None

    if args.headless_test:
        time.sleep(1.0)
        log.info("✅ Headless test verification succeeded.")
        return 0

    if args.headless:
        log.info("Running in headless mode. Press Ctrl+C to exit.")
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        return 0

    # Launch Master PyQt5 Native Window
    show_window_or_fallback(
        url=initial_url,
        title=title,
        width=width,
        height=height,
        icon_path=icon_path
    )

    if not _HAVE_PYQT:
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
    return 0

if __name__ == "__main__":
    sys.exit(main())
