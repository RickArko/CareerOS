"""Fetch and parse iCal feeds for upcoming local group events."""

from __future__ import annotations

import re
import urllib.request
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from urllib.error import HTTPError, URLError

if TYPE_CHECKING:
    from .models import LocalEvent

_USER_AGENT = "CareerOS-Local/1.0"

# iCal field extraction patterns.
_VEVENT_RE = re.compile(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", re.DOTALL)
_FIELD_RE = re.compile(r"^([A-Z][A-Z0-9_-]*?)(?:;[^:]*)?:(.*)", re.MULTILINE)


def _fetch_ical(url: str) -> str:
    """Fetch raw iCal text from a URL."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _USER_AGENT, "Accept": "text/calendar"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")


_SUPPORTED_PLATFORMS = {"meetup", "eventbrite"}


def _ical_url_from_platform(platform: str, platform_url: str) -> str | None:
    """Derive the iCal feed URL from a group's platform URL.

    Supports meetup.com and eventbrite.com. Returns ``None`` for other platforms.
    """
    if not platform_url:
        return None

    if platform == "meetup":
        url = platform_url.rstrip("/")
        url = re.sub(r"^https?://(www\.)?meetup\.com", "https://www.meetup.com", url)
        url = re.sub(r"/events/?$", "", url)
        return f"{url}/events/ical/"

    if platform == "eventbrite":
        # Eventbrite organizer pages expose iCal at /o/<org-slug>/ical/
        # Event pages expose iCal at /e/<event-slug>/ical/
        url = platform_url.rstrip("/")
        url = re.sub(
            r"^https?://(www\.)?eventbrite\.com",
            "https://www.eventbrite.com",
            url,
        )
        # Organizer page: /o/<slug>-<id> → append /ical/
        if "/o/" in url:
            return f"{url}/ical/"
        # Direct event page: already a single event, append /ical/
        if "/e/" in url:
            return f"{url}/ical/"
        return None

    return None


def _parse_ical_datetime(value: str) -> str:
    """Parse an iCal DTSTART/DTEND value to ISO format."""
    value = value.strip()
    try:
        if value.endswith("Z"):
            dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        elif "T" in value:
            dt = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        else:
            dt = datetime.strptime(value[:8], "%Y%m%d")
        return dt.isoformat()
    except ValueError:
        return value


def _unfold_ical(text: str) -> str:
    """Unfold iCal line continuations (RFC 5545 Section 3.1)."""
    return re.sub(r"\r?\n[ \t]", "", text)


def _parse_events(
    ical_text: str,
    *,
    group_slug: str = "",
    group_name: str = "",
    area: str = "",
) -> list[LocalEvent]:
    """Parse VEVENT blocks from iCal text into LocalEvent instances."""
    from .models import LocalEvent

    text = _unfold_ical(ical_text)
    events: list[LocalEvent] = []

    for match in _VEVENT_RE.finditer(text):
        block = match.group(1)
        fields: dict[str, str] = {}
        for fm in _FIELD_RE.finditer(block):
            key = fm.group(1).upper()
            val = fm.group(2).strip()
            # Unescape iCal text
            val = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";")
            fields[key] = val

        title = fields.get("SUMMARY", "")
        if not title:
            continue

        events.append(
            LocalEvent(
                group_slug=group_slug,
                group_name=group_name,
                area=area,
                title=title,
                start=_parse_ical_datetime(fields.get("DTSTART", "")),
                end=_parse_ical_datetime(fields.get("DTEND", "")),
                location=fields.get("LOCATION", ""),
                url=fields.get("URL", ""),
                description=fields.get("DESCRIPTION", "")[:500],
            )
        )

    return events


def fetch_group_events(
    group_meta: dict[str, Any],
    *,
    days_ahead: int = 60,
) -> list[LocalEvent]:
    """Fetch upcoming events for a tracked group.

    Parameters
    ----------
    group_meta:
        Frontmatter dict from a group.md file.
    days_ahead:
        Only return events within this many days from now.

    Returns
    -------
    list[LocalEvent]
        Upcoming events sorted by start date, or empty list on error.
    """
    platform = group_meta.get("platform", "")
    platform_url = group_meta.get("platform_url", "")

    ical_url = _ical_url_from_platform(platform, platform_url)
    if not ical_url:
        return []

    try:
        ical_text = _fetch_ical(ical_url)
    except (HTTPError, URLError, TimeoutError, OSError):
        return []

    slug = group_meta.get("_slug", "")
    name = group_meta.get("name", group_meta.get("title", ""))
    area = group_meta.get("area", "")

    events = _parse_events(ical_text, group_slug=slug, group_name=name, area=area)

    # Filter to upcoming events only.
    now = datetime.now(timezone.utc).isoformat()
    cutoff = _days_from_now(days_ahead)
    events = [e for e in events if e.start >= now and e.start <= cutoff]

    return sorted(events, key=lambda e: e.start)


def _days_from_now(days: int) -> str:
    """Return ISO datetime string for N days from now."""
    from datetime import timedelta

    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
