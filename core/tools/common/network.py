'''

Tools/network.py - Windows Wi-Fi and Connection Manager for MJ using netsh

'''

import subprocess
import logging
import re
log = logging.getLogger('MJ.network')
TOOL_PREFIX = 'network:'
IS_SILENT = False
TRIGGER_HINT = 'wifi status check karo, nearby networks list karo, connect to wifi HomeNet, disconnect wifi'

def run_netsh(args: list[str]) -> str:
    '''Run netsh command safely and decode stdout with fallbacks.'''

    try:
        cmd = ['netsh'] + args
        res = subprocess.run(cmd, capture_output=True, timeout=5)
        for encoding in ('oem', 'utf-8', 'cp1252'):
            try:
                try:
                    pass
                except Exception:
                    continue
            except Exception as e:
                log.warning(f'Failed to run netsh {' '.join(args)}: {e}')
                return ''
            return res.stdout.decode(encoding, errors='ignore')
    except Exception as e:
        log.warning(f'Failed to run netsh {' '.join(args)}: {e}')
        return ''
    try:
        return res.stdout.decode('utf-8', errors='replace')
    except Exception as e:
        log.warning(f'Failed to run netsh {' '.join(args)}: {e}')
        return ''

def get_wifi_status() -> str:
    '''Get connection details of the active Wi-Fi interface.'''

    out = run_netsh(['wlan', 'show', 'interfaces'])
    if not out or 'state' not in out.lower():
        return 'Wi-Fi interface details retrieve nahi ho paye Boss.'
    state = ssid = signal = desc = 'Unknown'
    for line in out.splitlines():
        line_clean = line.strip()
        if ':' in line_clean:
            key, val = [p.strip() for p in line_clean.split(':', 1)]
            key_lower = key.lower()
            if key_lower == 'state':
                state = val
            elif key_lower == 'ssid':
                ssid = val
            elif key_lower == 'signal':
                signal = val
            elif key_lower == 'description':
                desc = val
    if 'disconnected' in state.lower():
        return 'Wi-Fi abhi disconnected hai Boss.'
    return f"Wi-Fi Status: {state.capitalize()} Boss!\n- Network (SSID): '{ssid}'\n- Signal Strength: {signal}\n- Interface Device: {desc}"

def list_nearby_networks() -> str:
    '''List visible Wi-Fi networks along with their signal strength.'''

    out = run_netsh(['wlan', 'show', 'networks', 'mode=bssid'])
    if not out:
        return 'Nearby Wi-Fi networks list nahi ho paye Boss.'
    networks = []
    current_ssid = None
    for line in out.splitlines():
        line_clean = line.strip()
        ssid_match = re.match('^SSID\\s+\\d+\\s*:\\s*(.*)$', line_clean, re.IGNORECASE)
        if ssid_match:
            current_ssid = ssid_match.group(1).strip()
            if not current_ssid:
                current_ssid = '[Hidden Network]'
            continue
        signal_match = re.match('^Signal\\s*:\\s*(\\d+%)', line_clean, re.IGNORECASE)
        if not signal_match:
            continue
        if current_ssid:
            sig = signal_match.group(1)
            networks.append((current_ssid, sig))
            current_ssid = None
    if not networks:
        return 'Aas paas koi visible Wi-Fi networks nahi mile Boss.'
    dedup = {}
    for name, sig in networks:
        val = int(sig.replace('%', ''))
        if name not in dedup or val > dedup[name]:
            dedup[name] = val
    lines = ['Nearby Wi-Fi Networks Boss:']
    for idx, (name, val) in enumerate(sorted(dedup.items(), key=(lambda x: x[1]), reverse=True), 1):
        lines.append(f'{idx}. {name} (Signal: {val}%)')
    return '\n'.join(lines)

def connect_wifi(ssid: str) -> str:
    '''Attempt to connect to a saved Wi-Fi profile.'''

    ssid = ssid.strip()
    if not ssid:
        return 'SSID empty hai Boss.'
    out = run_netsh(['wlan', 'connect', f'name={ssid}'])
    if 'Connection request was completed successfully' in out:
        return f"'{ssid}' network se connect karne ka request send kar diya hai Boss! Ek baar status check kar lijiye."
    profile_check = run_netsh(['wlan', 'show', 'profiles'])
    if ssid.lower() not in profile_check.lower():
        return f"Boss, '{ssid}' ka pre-configured profile system me nahi mila. Pehle windows me manual connect karke profile save kijiye."
    return f"'{ssid}' se connect karne me error aayi: {out.strip()}"

def disconnect_wifi() -> str:
    '''Disconnect active Wi-Fi connection.'''

    out = run_netsh(['wlan', 'disconnect'])
    if 'disconnection request was completed' in out.lower() or 'completed successfully' in out.lower():
        return 'Wi-Fi network successfully disconnect kar diya hai Boss.'
    return f'Disconnect karne me error aayi: {out.strip()}'

def run(query: str='') -> str:
    query = query.strip()
    if not query:
        return "Network command format empty hai Boss. Try 'status', 'list', 'connect|SSID', or 'disconnect'."
    parts = query.split('|')
    action = parts[0].strip().lower()
    if action == 'status':
        return get_wifi_status()
    if action == 'list':
        return list_nearby_networks()
    if action == 'connect':
        if len(parts) < 2:
            return 'Kis Wi-Fi network se connect karna hai SSID batayein Boss.'
        return connect_wifi(parts[1])
    if action == 'disconnect':
        return disconnect_wifi()
    return f"Unknown network action: '{action}'. Try 'status', 'list', 'connect', or 'disconnect'."

