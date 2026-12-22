"""Tracked dates as an iCalendar file (RFC 5545)."""
import hashlib
from datetime import date, datetime, timedelta, timezone


def _escape(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines may hold 75 bytes; longer ones continue on the next line after a space."""
    pieces, current = [], ""
    for char in line:
        if len((current + char).encode()) > 73:
            pieces.append(current)
            current = ""
        current += char
    return "\r\n ".join([*pieces, current])


def build(items: list[dict]) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Fullride//EN", "CALSCALE:GREGORIAN"]
    for item in items:
        day = date.fromisoformat(item["date"])
        projected = "Projected, not confirmed: " if item["projected"] else ""
        about = "\n".join(filter(None, [
            "This date repeats last year's. Check the official page." if projected else "",
            f"Next: {item['next_action']}" if item["next_action"] else "", f"Status: {item['status']}", item["notes"], item["url"]]))
        lines += ["BEGIN:VEVENT", f"UID:{hashlib.sha256(item['key'].encode()).hexdigest()[:32]}@fullride", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_escape(projected + item['name'])}", f"DESCRIPTION:{_escape(about)}",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escape(item['name'])}", "TRIGGER:-P14D", "END:VALARM",
                  "END:VEVENT"]
    return "\r\n".join(map(_fold, [*lines, "END:VCALENDAR"])) + "\r\n"
