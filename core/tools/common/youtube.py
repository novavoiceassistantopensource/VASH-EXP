"""
core/tools/common/youtube.py — YouTube search and browser playback tool.
"""

import re
import urllib.parse
import urllib.request
import webbrowser
import logging

log = logging.getLogger("Core.Tools.YouTube")

TOOL_PREFIX = "youtube:"
IS_SILENT = False
TRIGGER_HINT = "youtube pe gaana chalao, play video on youtube, search youtube, relaxing music on youtube"


def _clean_query(raw: str) -> str:
    q = (raw or "").strip()
    if "|" in q:
        action, rest = q.split("|", 1)
        if action.strip().lower() in ("play", "search", "watch", "open", "play_song", "play_video"):
            q = rest.strip()
    return q


def _find_first_video_url(query: str) -> str:
    encoded = urllib.parse.quote_plus(query)
    search_url = f"https://www.youtube.com/results?search_query={encoded}"
    req = urllib.request.Request(
        search_url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=6) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    # Skip empty/invalid matches and grab the first real 11-char videoId
    match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
    if match:
        return f"https://www.youtube.com/watch?v={match.group(1)}"
    return search_url


def run(query: str = "") -> str:
    q = _clean_query(query)
    if not q:
        return "YouTube par kya play karun Boss?"

    try:
        url = _find_first_video_url(q)
    except Exception as e:
        log.warning(f"YouTube lookup fallback for '{q}': {e}")
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"

    try:
        opened = webbrowser.open(url)
        if not opened:
            log.warning(f"webbrowser.open returned False for {url}")
        if "watch?v=" in url:
            return f"YouTube par '{q}' play kar rahi hoon Boss: {url}"
        return f"YouTube par '{q}' search open kar diya hai Boss: {url}"
    except Exception as e:
        log.error(f"Failed to open browser for YouTube URL {url}: {e}")
        return f"YouTube open karne mein error aaya Boss: {e}"
