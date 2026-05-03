"""Write discovered jobs as markdown files into the db/ workspace."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import ScoredJob


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


_SLUG_RE = re.compile(r"[^\w\s-]")
_WS_RE = re.compile(r"[\s_]+")


def _slugify(text: str) -> str:
    slug = _SLUG_RE.sub("", text.lower())
    slug = _WS_RE.sub("-", slug)
    return slug.strip("-")


def _write_file(path: Path, content: str, mode: str) -> list[Path]:
    if mode == "skip" and path.exists():
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return [path]


def write_discovered_jobs(
    scored_jobs: list[ScoredJob],
    root: Path,
    *,
    mode: str = "skip",
) -> list[Path]:
    """Write scored jobs as markdown under ``root/jobs/<company>/<role>/``.

    Parameters
    ----------
    scored_jobs:
        Jobs to write (already filtered and deduplicated).
    root:
        The ``db/`` workspace root.
    mode:
        ``"skip"`` — do not overwrite existing files.
        ``"overwrite"`` — always write.

    Returns
    -------
    list[Path]
        Paths of files actually written.
    """
    root = Path(root).expanduser().resolve()
    written: list[Path] = []

    for scored in scored_jobs:
        job = scored.job
        company_slug = _slugify(job.company)
        role_slug = _slugify(job.title)
        if not company_slug or not role_slug:
            continue

        path = root / "jobs" / company_slug / role_slug / "posting.md"
        content = _render_markdown(scored)
        written.extend(_write_file(path, content, mode))

    return written


def _render_markdown(scored: ScoredJob) -> str:
    job = scored.job
    tags_yaml = "\n".join(f"  - {t}" for t in [*job.tags, "auto-discovered"])
    collected_at = _now_iso()

    lines = [
        "---",
        f"title: {job.title}",
        "kind: job_posting",
        f"company: {job.company}",
        f"role: {job.title}",
        "status: active",
        f"source: {job.source}",
        f"source_id: {job.source_id}",
        f"url: {job.url}",
        f"relevance_score: {scored.relevance_score}",
        f"discovered_at: {job.discovered_at}",
        f"collected_at: {collected_at}",
        f"last_seen: {collected_at}",
        f"posted_date: {job.posted_date}" if job.posted_date else "posted_date:",
        f"location: {job.location}",
        f"remote: {str(job.remote).lower()}",
        f"salary: {job.salary_range}",
        "tags:",
        tags_yaml,
        "---",
        f"# {job.title}",
        "",
        f"**Company:** {job.company}",
    ]

    if job.location:
        loc_label = f"{job.location} (Remote)" if job.remote else job.location
        lines.append(f"**Location:** {loc_label}")
    if job.salary_range:
        lines.append(f"**Salary:** {job.salary_range}")
    if job.posted_date:
        lines.append(f"**Posted:** {job.posted_date}")
    if job.url:
        lines.append(f"**URL:** {job.url}")

    lines.append("")

    # Relevance section.
    lines.append("## Relevance")
    lines.append(f"- Score: {scored.relevance_score}")
    if scored.matched_terms:
        lines.append(f"- Matched: {', '.join(scored.matched_terms)}")
    if scored.unmatched_terms:
        lines.append(f"- Gaps: {', '.join(scored.unmatched_terms)}")
    lines.append("")

    # Full posting text.
    if job.description:
        lines.append("## Job Description")
        lines.append("")
        lines.append(job.description)
        lines.append("")

    return "\n".join(lines)
