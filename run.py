'''
run.py — Single Universal Entrypoint for the Universal Voice Assistant Application.
Usage:
    python run.py
    python run.py --product mj
    python run.py --product nova
    python run.py --product eleven
    python run.py --headless
'''

import sys
import os
import pathlib

class _SafeStream:
    def write(self, s):
        pass

    def flush(self):
        pass

    def isatty(self):
        return False


if sys.stdout is None:
    sys.stdout = _SafeStream()
if sys.stderr is None:
    sys.stderr = _SafeStream()
if sys.platform == 'win32':
    import subprocess
    _orig_popen_init = subprocess.Popen.__init__
    def _silent_popen_init(self, *args, **kwargs):
        cflags = kwargs.get('creationflags', 0)
        cflags |= getattr(subprocess, 'CREATE_NO_WINDOW', 134217728)
        kwargs['creationflags'] = cflags
        sinfo = kwargs.get('startupinfo')
        if sinfo is None:
            sinfo = subprocess.STARTUPINFO()
        sinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        sinfo.wShowWindow = 0
        kwargs['startupinfo'] = sinfo
        _orig_popen_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _silent_popen_init
_ROOT = pathlib.Path(__file__).parent.resolve()
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if len(sys.argv) > 1 and sys.argv[1] == '--glow':
    port_arg = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 8765
    pid_arg = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else None
    from core.ui.desktop_edge_glow import run_standalone_glow
    run_standalone_glow(port_arg, pid_arg)
    sys.exit(0)
from core.config.env_manager import sync_registry_to_env, sync_profile_to_env
from launcher.main import main
if __name__ == '__main__':
    for prod in ('eleven', 'mj', 'nova'):
        sync_profile_to_env(prod)
    sync_registry_to_env()
    sys.exit(main())
