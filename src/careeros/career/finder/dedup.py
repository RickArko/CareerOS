"""Deduplication of discovered jobs against the existing catalog."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..store import CareerStore
    from .models import ScoredJob

_SLUG_RE = re.compile(r"[^\w\s-]")
_WS_RE = re.compile(r"[\s_]+")


def _slugify(text: str) -> str:
    """Convert text to a filesystem-safe lowercase slug."""
    slug = _SLUG_RE.sub("", text.lower())
    slug = _WS_RE.sub("-", slug)
    return slug.strip("-")


def deduplicate(
    scored_jobs: list[ScoredJob],
    store: CareerStore,
) -> tuple[list[ScoredJob], list[ScoredJob]]:
    """Partition *scored_jobs* into (new, duplicates).

    Checks for duplicates via:
    1. Expected filesystem path match.
    2. Title + company FTS match in the store.
    """
    new: list[ScoredJob] = []
    duplicates: list[ScoredJob] = []

    for scored in scored_jobs:
        job = scored.job
        company_slug = _slugify(job.company)
        role_slug = _slugify(job.title)

        # Strategy 1: check expected path.
        expected_rel = f"db/jobs/{company_slug}/{role_slug}/posting.md"
        existing = store.get_document(expected_rel)
        if existing is not None:
            duplicates.append(scored)
            continue

        # Strategy 2: FTS match on title + company.
        query = f"{job.title} {job.company}"
        matches = store.search_documents(query, kind="job_posting", limit=3)
        is_dup = False
        for match in matches:
            if _slugify(str(match.get("company", ""))) == company_slug and _slugify(
                str(match.get("title", ""))
            ) == _slugify(job.title):
                is_dup = True
                break
        if is_dup:
            duplicates.append(scored)
        else:
            new.append(scored)

    return new, duplicates
