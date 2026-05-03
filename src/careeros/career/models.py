"""Data models for the career knowledge base."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CareerDocument:
    """Normalized document captured from the local `db/` tree."""

    path: str
    rel_path: str
    title: str
    kind: str
    source_type: str
    company: str = ""
    role: str = ""
    status: str = ""
    tags: list[str] = field(default_factory=list)
    body: str = ""
    metadata: dict[str, object] = field(default_factory=dict)
    sha256: str = ""
    modified_at: str = ""
    indexed_at: str = field(default_factory=_now_iso)


@dataclass(frozen=True)
class BriefMatch:
    """A profile document that strongly overlaps with a job target."""

    path: str
    rel_path: str
    title: str
    kind: str
    company: str = ""
    role: str = ""
    score: float = 0.0
    overlap_terms: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CareerBrief:
    """LLM-friendly and human-friendly summary for a target application."""

    target_path: str
    target_rel_path: str
    target_title: str
    target_kind: str
    company: str = ""
    role: str = ""
    status: str = ""
    query_terms: list[str] = field(default_factory=list)
    supporting_docs: list[BriefMatch] = field(default_factory=list)
    uncovered_terms: list[str] = field(default_factory=list)
