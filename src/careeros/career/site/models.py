"""Data models for job site generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class SiteExperienceGroup:
    """A labeled group of bullet highlights within an experience entry."""

    label: str
    bullets: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SiteExperience:
    """A single work experience entry for the generated site."""

    company: str
    role: str
    start: str
    end: str
    highlights: list[str] = field(default_factory=list)
    location: str = ""
    context: str = ""
    groups: list[SiteExperienceGroup] = field(default_factory=list)


@dataclass(frozen=True)
class SiteProject:
    """A portfolio project entry for the generated site."""

    name: str
    description: str
    url: str
    tech_tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SiteSkill:
    """A skill entry with optional proficiency level."""

    name: str
    proficiency: int | None = None


@dataclass(frozen=True)
class SiteMetric:
    """A hero-row stat card (e.g. "10+" / "Years Experience")."""

    num: str
    label: str


@dataclass(frozen=True)
class SiteAlignment:
    """A "Why This Role" tile: what the role needs + proof Rick fills it."""

    need: str
    proof: str


@dataclass(frozen=True)
class SiteStackCategory:
    """A categorized row of the Technical Stack grid."""

    label: str
    items: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SiteEducation:
    """An education entry."""

    school: str
    detail: str


@dataclass(frozen=True)
class SiteDeployment:
    """Tracks a deployed job application site."""

    token: str
    company: str
    role: str
    url: str
    created_at: datetime
    expires_at: datetime
    status: str  # "active", "expired", "revoked"
    local_path: Path


@dataclass(frozen=True)
class JobSiteData:
    """All content needed to render a tailored job application site."""

    company: str
    role: str
    summary: str
    experiences: list[SiteExperience] = field(default_factory=list)
    projects: list[SiteProject] = field(default_factory=list)
    skills: list[SiteSkill] = field(default_factory=list)
    resume_path: Path | None = None
    metrics: list[SiteMetric] = field(default_factory=list)
    alignments: list[SiteAlignment] = field(default_factory=list)
    stack: list[SiteStackCategory] = field(default_factory=list)
    education: list[SiteEducation] = field(default_factory=list)
    primary_tags: list[str] = field(default_factory=list)
    secondary_tags: list[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=_now_utc)
