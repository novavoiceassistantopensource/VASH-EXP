'''

Tools/search.py - Smart Hybrid Search (Background RSS & Edge Screen-Copy Fallback)

'''

import subprocess
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import time
import win32gui
import win32con
import win32api
import win32process
import win32clipboard
import pyautogui
import logging
log = logging.getLogger('MJ.search')
TOOL_PREFIX = 'edge_search:'
IS_SILENT = False
TRIGGER_HINT = 'kuch bhi dhundo, search karo, google karo, edge pe dekho'

def force_foreground(hwnd):
    try:
        curr_fg = win32gui.GetForegroundWindow()
        if curr_fg == hwnd:
            return True
        fg_thread, _ = win32process.GetWindowThreadProcessId(curr_fg)
        target_thread, _ = win32process.GetWindowThreadProcessId(hwnd)
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
        if fg_thread != target_thread and fg_thread != 0:
            win32process.AttachThreadInput(target_thread, fg_thread, True)
            win32gui.SetForegroundWindow(hwnd)
            win32gui.SetActiveWindow(hwnd)
            win32process.AttachThreadInput(target_thread, fg_thread, False)
            return True
        win32gui.SetForegroundWindow(hwnd)
        win32gui.SetActiveWindow(hwnd)
    except Exception:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return False
    return True

def find_edge_hwnd(query: str):
    matches = []
    q_clean = query.lower().replace(' ', '')
    def callback(hwnd, extra):
        if win32gui.IsWindowVisible(hwnd):
            cls = win32gui.GetClassName(hwnd)
            if cls == 'Chrome_WidgetWin_1':
                title = win32gui.GetWindowText(hwnd).lower()
                if 'bing' in title or 'google' in title or 'edge' in title or q_clean in title.replace(' ', ''):
                    matches.append(hwnd)
        return True

    win32gui.EnumWindows(callback, None)
    if matches:
        return matches[0]

def get_clipboard_text() -> str:
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
    except Exception:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass
        return ''
    return data

def fetch_ddg_search(query: str) -> str:
    try:
        from bs4 import BeautifulSoup
        import re
        escaped_query = urllib.parse.quote(query)
        url = 'https://lite.duckduckgo.com/lite/'
        data = urllib.parse.urlencode({'q': query}).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
        with urllib.request.urlopen(req, timeout=5) as response:
            html = response.read()
        soup = BeautifulSoup(html, 'html.parser')
        results = []
        rows = soup.find_all('tr')
        i = 0
        while i < len(rows) - 2:
            tr_title = rows[i]
            tr_snippet = rows[i + 1]
            tr_url = rows[i + 2]
            snippet_td = tr_snippet.find('td', class_='result-snippet')
            if snippet_td:
                title_a = tr_title.find('a')
                title_text = title_a.get_text().strip() if title_a else tr_title.get_text().strip()
                title_text = re.sub('^\\d+\\.\\s*', '', title_text)
                snippet_text = snippet_td.get_text().strip()
                url_a = tr_url.find('a')
                url_text = url_a.get_text().strip() if url_a else tr_url.get_text().strip()
                results.append({'title': title_text, 'snippet': snippet_text, 'url': url_text})
                i += 3
            else:
                i += 1
        if not results:
            return ''
        output_lines = []
        for idx, r in enumerate(results[:4]):
            output_lines.append(f'{idx + 1}. {r['title']}\n   Snippet: {r['snippet']}\n   Source: {r['url']}')
    except Exception as e:
        log.warning(f'DuckDuckGo Lite background search failed: {e}')
        return ''
    return '\n\n'.join(output_lines)

def fetch_rss_search(query: str) -> str:
    try:
        escaped_query = urllib.parse.quote(query)
        url = f'https://news.google.com/rss/search?q={escaped_query}&hl=en-IN&gl=IN&ceid=IN:en'
        req = urllib.request.Request(url, headers={'User-Agent': 'curl'})
        with urllib.request.urlopen(req, timeout=4) as r:
            xml_data = r.read()
        root = ET.fromstring(xml_data)
        items = root.findall('.//item')[:4]
        if not items:
            return ''
        articles = []
        for item in items:
            title = item.find('title').text
            if ' - ' in title:
                title = title.rsplit(' - ', 1)[0]
            articles.append(title.strip())
    except Exception as e:
        log.warning(f'RSS background search failed: {e}')
        return ''
    return '\n'.join(articles)

def run(query: str) -> str:
    query = query.strip()
    if not query:
        return 'Kya search karun boss?'
    query_lower = query.lower().strip()
    if query_lower in ('close', 'stop', 'close screen', 'stop screen', 'close browser', 'stop browser', 'window close', 'close window'):
        log.info('Closing browser/search overlay...')
        try:
            from Eleven.eleven import safe_bridge_emit as eleven_emit
            eleven_emit('closeWebPage')
        except Exception:
            pass
        try:
            from mj import safe_bridge_emit as root_emit
            root_emit('closeWebPage')
        except Exception:
            pass
        return 'Browser screen close kar rahi hoon Boss!'
    log.info(f"Starting search for: '{query}'")
    query_lower = query.lower().strip()
    check_q = query_lower.replace('open ', '').strip()
    known_sites = {'youtube': 'https://www.youtube.com', 'google': 'https://www.google.com', 'facebook': 'https://www.facebook.com', 'gmail': 'https://mail.google.com', 'whatsapp': 'https://web.whatsapp.com', 'spotify': 'https://open.spotify.com', 'github': 'https://www.github.com', 'chatgpt': 'https://chat.openai.com', 'wikipedia': 'https://www.wikipedia.org'}
    is_direct_website = False
    target_url = None
    if check_q in known_sites:
        is_direct_website = True
        target_url = known_sites[check_q]
    elif '.' in check_q and ' ' not in check_q:
        is_direct_website = True
        target_url = check_q if check_q.startswith('http') else f'https://{check_q}'
    def safe_emit(signal_name: str, *args):
        try:
            from Eleven.eleven import safe_bridge_emit as eleven_emit
            eleven_emit(signal_name, *args)
        except Exception:
            pass
        try:
            from mj import safe_bridge_emit as root_emit
            root_emit(signal_name, *args)
        except Exception:
            pass
        try:
            from Nova.nova import safe_bridge_emit as nova_emit
            nova_emit(signal_name, *args)
        except Exception:
            return

    if is_direct_website and target_url:
        log.info(f"Direct website request detected for query '{query}'. Opening in UI overlay: {target_url}")
        safe_emit('openWebPage', target_url, f'Web: {query}')
        return f"Boss, maine screen par website '{query}' open kar di hai."
    url = 'https://www.bing.com/search?q=' + urllib.parse.quote(query)
    log.info(f'Opening search URL inside UI overlay: {url}')
    safe_emit('openWebPage', url, f'Search: {query}')
    ddg_results = fetch_ddg_search(query)
    if ddg_results:
        log.info('Background DDG search succeeded.')
        return f'[SYSTEM] Background Search Results for query "{query}":\n{ddg_results}\n\nInstruction: Read the results to the Boss and summarize the answer in your warm Hinglish voice. Confirm that you have opened the search page on Edge.'
    rss_results = fetch_rss_search(query)
    if rss_results:
        log.info('Background RSS search succeeded.')
        return f'[SYSTEM] Background Search Results for query "{query}":\n{rss_results}\n\nInstruction: Read the results to the Boss and summarize the answer in your warm Hinglish voice. Confirm that you have opened the search page on Edge.'
    return f"Edge pe '{query}' search kar diya hai Boss, aap screen par check kar lijiye."

