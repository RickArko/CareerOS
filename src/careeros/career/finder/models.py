"""Data models for the job finder."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class SourceConfig:
    """Configuration for a single job board source."""

    name: str
    enabled: bool = True
    base_url: str = ""
    extra: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class FinderConfig:
    """Top-level finder configuration."""

    sources: list[SourceConfig] = field(default_factory=list)
    min_relevance: float = 0.3
    max_results_per_source: int = 25
    location: str = ""
    remote_ok: bool = True
    keywords_override: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DiscoveredJob:
    """A job listing discovered from an external source."""

    source: str
    source_id: str
    title: str
    company: str
    url: str
    location: str = ""
    remote: bool = False
    description: str = ""
    salary_range: str = ""
    posted_date: str = ""
    tags: list[str] = field(default_factory=list)
    raw_data: dict[str, object] = field(default_factory=dict)
    discovered_at: str = field(default_factory=_now_iso)


@dataclass(frozen=True)
class ScoredJob:
    """A discovered job with relevance scoring against the user's profile."""

    job: DiscoveredJob
    relevance_score: float = 0.0
    matched_terms: list[str] = field(default_factory=list)
    unmatched_terms: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SearchRun:
    """Record of a single finder search execution."""

    run_id: str
    query_terms: list[str] = field(default_factory=list)
    sources_queried: list[str] = field(default_factory=list)
    total_found: int = 0
    total_relevant: int = 0
    total_saved: int = 0
    total_duplicates: int = 0
    started_at: str = field(default_factory=_now_iso)
    finished_at: str = ""


@dataclass(frozen=True)
class ProfileQuery:
    """Extracted search profile from user's career documents."""

    terms: list[str] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
