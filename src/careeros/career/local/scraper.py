"""Scrape public group metadata from Meetup/Eventbrite pages."""

from __future__ import annotations

import re
import urllib.request
from typing import Any
from urllib.error import HTTPError, URLError

_USER_AGENT = "CareerOS-Local/1.0"

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_MEMBERS_RE = re.compile(r"([\d,]+)\s*members?", re.IGNORECASE)
_META_DESC_RE = re.compile(
    r'<meta\s+(?:name|property)=["\'](?:og:description|description)["\']'
    r'\s+content=["\']([^"\']*)["\']',
    re.IGNORECASE,
)
_META_DESC_RE2 = re.compile(
    r'<meta\s+content=["\']([^"\']*)["\']'
    r'\s+(?:name|property)=["\'](?:og:description|description)["\']',
    re.IGNORECASE,
)
_CITY_STATE_RE = re.compile(
    r"(?:located in|based in|from)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)*),\s*([A-Z]{2})",
    re.IGNORECASE,
)
# Meetup pages often have location in a specific pattern.
_MEETUP_LOCATION_RE = re.compile(
    r'"city"\s*:\s*"([^"]+)".*?"state"\s*:\s*"([^"]*)"', re.DOTALL
)


def _fetch_html(url: str) -> str:
    """Fetch raw HTML from a URL."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "text/html",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _extract_meetup_slug(url: str) -> str:
    """Extract the group slug from a Meetup URL."""
    url = url.rstrip("/")
    # https://www.meetup.com/pythonsd/ → pythonsd
    match = re.search(r"meetup\.com/([^/?#]+)", url)
    return match.group(1) if match else ""


def _extract_eventbrite_slug(url: str) -> str:
    """Extract organizer slug from an Eventbrite URL."""
    url = url.rstrip("/")
    # https://www.eventbrite.com/o/org-name-12345 → org-name-12345
    match = re.search(r"eventbrite\.com/o/([^/?#]+)", url)
    return match.group(1) if match else ""


def _clean_title(title: str, platform: str) -> str:
    """Clean up a scraped page title to a group name."""
    title = title.strip()
    # Meetup: "Group Name | Meetup" or "Group Name (City, ST) | Meetup"
    if platform == "meetup":
        title = re.sub(r"\s*\|\s*Meetup\s*$", "", title)
        title = re.sub(r"\s*\([^)]+\)\s*$", "", title)
    # Eventbrite: "Org Name | Eventbrite"
    if platform == "eventbrite":
        title = re.sub(r"\s*\|\s*Eventbrite\s*$", "", title)
    return title.strip()


def scrape_meetup_group(url: str) -> dict[str, Any]:
    """Scrape public metadata from a Meetup group page.

    Returns a dict with keys matching LocalGroup fields.
    """
    url = url.rstrip("/")
    url = re.sub(r"^https?://(www\.)?meetup\.com", "https://www.meetup.com", url)
    slug = _extract_meetup_slug(url)

    result: dict[str, Any] = {
        "slug": slug,
        "name": slug,
        "platform": "meetup",
        "platform_url": url,
        "city": "",
        "state": "",
        "size": 0,
        "description": "",
    }

    try:
        html = _fetch_html(url)
    except (HTTPError, URLError, TimeoutError, OSError):
        return result

    # Extract title.
    title_match = _TITLE_RE.search(html)
    if title_match:
        result["name"] = _clean_title(title_match.group(1), "meetup")

    # Extract member count.
    members_match = _MEMBERS_RE.search(html)
    if members_match:
        result["size"] = int(members_match.group(1).replace(",", ""))

    # Extract location from JSON-LD or structured data.
    loc_match = _MEETUP_LOCATION_RE.search(html)
    if loc_match:
        result["city"] = loc_match.group(1)
        result["state"] = loc_match.group(2)

    # Extract description.
    desc_match = _META_DESC_RE.search(html) or _META_DESC_RE2.search(html)
    if desc_match:
        result["description"] = desc_match.group(1)[:300]

    return result


def scrape_eventbrite_organizer(url: str) -> dict[str, Any]:
    """Scrape public metadata from an Eventbrite organizer page.

    Returns a dict with keys matching LocalGroup fields.
    """
    url = url.rstrip("/")
    url = re.sub(
        r"^https?://(www\.)?eventbrite\.com",
        "https://www.eventbrite.com",
        url,
    )
    slug = _extract_eventbrite_slug(url)

    result: dict[str, Any] = {
        "slug": slug,
        "name": slug,
        "platform": "eventbrite",
        "platform_url": url,
        "city": "",
        "state": "",
        "size": 0,
        "description": "",
    }

    try:
        html = _fetch_html(url)
    except (HTTPError, URLError, TimeoutError, OSError):
        return result

    title_match = _TITLE_RE.search(html)
    if title_match:
        result["name"] = _clean_title(title_match.group(1), "eventbrite")

    desc_match = _META_DESC_RE.search(html) or _META_DESC_RE2.search(html)
    if desc_match:
        result["description"] = desc_match.group(1)[:300]

    return result


def scrape_group_url(url: str) -> dict[str, Any]:
    """Auto-detect platform and scrape group metadata from a URL."""
    if "meetup.com" in url:
        return scrape_meetup_group(url)
    if "eventbrite.com" in url:
        return scrape_eventbrite_organizer(url)
    return {"slug": "", "name": "", "platform": "unknown", "platform_url": url}
