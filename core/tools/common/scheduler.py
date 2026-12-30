"""
core/tools/common/scheduler.py — Schedule & calendar tool backed by feature_handlers.
"""

import datetime
import logging
from core.bridge.feature_handlers import (
    get_calendar_events,
    create_calendar_event,
    delete_calendar_event,
)

log = logging.getLogger("Core.Tools.Scheduler")

TOOL_PREFIX = "schedule:"
IS_SILENT = False
TRIGGER_HINT = "schedule list, what is on my schedule, today's schedule, add event, delete event"


def _format_events(events: list, heading: str = "Schedule") -> str:
    if not events:
        return f"Aapke {heading.lower()} mein abhi koi event nahi hai Boss."
    lines = [f"{heading}:"]
    for ev in events:
        date = ev.get("date", "")
        time_s = ev.get("time", "")
        title = ev.get("title", "Untitled Event")
        ev_id = ev.get("id", "")
        cat = ev.get("category", "")
        meta = " ".join(p for p in (date, time_s) if p).strip()
        extra = f" ({cat})" if cat else ""
        lines.append(f"- [{ev_id}] {meta} — {title}{extra}")
    return "\n".join(lines)


def run(query: str = "") -> str:
    raw = (query or "").strip()
    if not raw or raw.lower() in ("list", "all", "show", "view"):
        try:
            events = get_calendar_events()
            return _format_events(events, "Your Schedule")
        except Exception as e:
            log.error(f"schedule:list failed: {e}")
            return f"Schedule load karne mein error aaya Boss: {e}"

    lower = raw.lower()
    if lower in ("today", "list_today", "aaj"):
        try:
            today_iso = datetime.date.today().isoformat()
            events = [e for e in get_calendar_events() if str(e.get("date", "")).startswith(today_iso)]
            return _format_events(events, f"Today's Schedule ({today_iso})")
        except Exception as e:
            log.error(f"schedule:today failed: {e}")
            return f"Aaj ka schedule load karne mein error aaya Boss: {e}"

    parts = [p.strip() for p in raw.split("|")]
    action = parts[0].lower()

    if action in ("add", "create", "new") and len(parts) >= 2:
        title = parts[1]
        date_s = parts[2] if len(parts) >= 3 and parts[2] else datetime.date.today().isoformat()
        time_s = parts[3] if len(parts) >= 4 and parts[3] else "10:00"
        desc = parts[4] if len(parts) >= 5 else ""
        try:
            res = create_calendar_event({
                "title": title,
                "date": date_s,
                "time": time_s,
                "description": desc,
                "category": "personal",
            })
            if res.get("success"):
                return f"Schedule mein add kar diya Boss: '{title}' on {date_s} at {time_s}."
            return "Event add nahi ho paya Boss."
        except Exception as e:
            log.error(f"schedule:add failed: {e}")
            return f"Event add karne mein error aaya Boss: {e}"

    if action in ("delete", "remove", "cancel") and len(parts) >= 2:
        target_id = parts[1]
        try:
            delete_calendar_event(target_id)
            return f"Event '{target_id}' delete kar diya Boss."
        except Exception as e:
            log.error(f"schedule:delete failed: {e}")
            return f"Event delete karne mein error aaya Boss: {e}"

    # Fallback: return all events for unrecognized read-like queries
    try:
        events = get_calendar_events()
        return _format_events(events, "Your Schedule")
    except Exception as e:
        return f"Schedule command samajh nahi aaya Boss: {e}"
