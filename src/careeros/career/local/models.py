"""Data models for local meetup and networking groups."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class LocalGroup:
    """A local meetup or networking group."""

    slug: str
    name: str
    area: str
    city: str = ""
    state: str = ""
    platform: str = "meetup"
    platform_url: str = ""
    website: str = ""
    discord: str = ""
    slack: str = ""
    size: int = 0
    cadence: str = "monthly"
    focus: list[str] = field(default_factory=list)
    relevance: list[str] = field(default_factory=list)
    last_checked: str = field(default_factory=_now_iso)
    status: str = "active"
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AreaConfig:
    """Geographic area definition."""

    code: str
    label: str
    lat: float = 0.0
    lon: float = 0.0
    radius_mi: int = 50


@dataclass(frozen=True)
class TravelWindow:
    """Temporary travel window for watching groups in a remote area."""

    area: str
    from_date: str = ""
    to_date: str = ""
    reason: str = ""


@dataclass(frozen=True)
class LocalEvent:
    """An upcoming event from a local group."""

    group_slug: str
    group_name: str
    area: str
    title: str
    start: str = ""
    end: str = ""
    location: str = ""
    url: str = ""
    description: str = ""


@dataclass(frozen=True)
class LocalConfig:
    """Top-level local groups configuration."""

    home_areas: list[str] = field(default_factory=list)
    areas: dict[str, AreaConfig] = field(default_factory=dict)
    travel: list[TravelWindow] = field(default_factory=list)
    watch_groups: list[str] = field(default_factory=list)
