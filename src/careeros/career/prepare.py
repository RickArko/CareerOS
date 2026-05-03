"""Scaffold reusable application assets from a job posting."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import CareerBrief


@dataclass(frozen=True)
class PrepareResult:
    """Summary of files created for an application workspace."""

    job_dir: Path
    written: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)


def prepare_application_assets(
    brief: CareerBrief,
    posting_doc: dict[str, Any],
    *,
    mode: str = "skip",
    write_brief: bool = True,
) -> PrepareResult:
    """Create draft application files next to a job posting."""
    if brief.target_kind != "job_posting":
        raise ValueError("prepare requires a job_posting target")
    if mode not in {"skip", "overwrite"}:
        raise ValueError("mode must be 'skip' or 'overwrite'")

    job_dir = Path(brief.target_path).expanduser().resolve().parent
    metadata = posting_doc.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}

    source_url = str(metadata.get("url", "")).strip()
    tags = [str(tag).strip() for tag in posting_doc.get("tags", []) if str(tag).strip()]
    is_stub = "stub-import" in tags or bool(metadata.get("stub"))

    paths_to_content: dict[Path, str] = {
        job_dir / "application.md": _render_application_md(
            brief,
            source_url=source_url,
            is_stub=is_stub,
            tags=tags,
        ),
        job_dir / "resume.md": _render_resume_md(
            brief,
            source_url=source_url,
            tags=tags,
        ),
        job_dir / "cover_letter.md": _render_cover_letter_md(
            brief,
            source_url=source_url,
        ),
        job_dir / "notes.md": _render_notes_md(
            brief,
            source_url=source_url,
            is_stub=is_stub,
        ),
    }

    if write_brief:
        from .briefing import render_brief_markdown

        paths_to_content[job_dir / "brief.md"] = render_brief_markdown(brief)

    written: list[Path] = []
    skipped: list[Path] = []

    for path, content in paths_to_content.items():
        if mode == "skip" and path.exists():
            skipped.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)

    return PrepareResult(job_dir=job_dir, written=written, skipped=skipped)


def _render_application_md(
    brief: CareerBrief,
    *,
    source_url: str,
    is_stub: bool,
    tags: list[str],
) -> str:
    yaml_tags = "\n".join(
        f"  - {tag}" for tag in _unique_tags(["application", "prepared", *tags[:4]])
    )
    priorities = (
        ", ".join(brief.query_terms[:8]) or "review the posting for core priorities"
    )
    gaps = ", ".join(brief.uncovered_terms[:8]) or "none noted yet"

    evidence_lines = _render_supporting_docs(brief)
    stub_line = "yes" if is_stub else "no"
    source_line = source_url or "Add the direct employer application URL here."

    return "\n".join(
        [
            "---",
            f"title: Application Plan — {brief.role or brief.target_title}",
            "kind: application",
            f"company: {brief.company}",
            f"role: {brief.role}",
            "status: drafting",
            "tags:",
            yaml_tags,
            "---",
            "# Application Plan",
            "",
            "## Target",
            f"- Posting: `{brief.target_rel_path}`",
            f"- Source URL: {source_line}",
            f"- Imported stub: {stub_line}",
            "- Submission: Manual via the official employer or LinkedIn flow",
            "",
            "## Tailoring Priorities",
            f"- Priorities: {priorities}",
            f"- Potential gaps to address: {gaps}",
            "",
            "## Evidence To Use",
            *evidence_lines,
            "",
            "## Assets",
            "- Resume draft: `resume.md`",
            "- Cover letter draft: `cover_letter.md`",
            "- Evidence brief: `brief.md`",
            "- Research / status log: `notes.md`",
            "",
            "## Submission Checklist",
            "- Verify the posting is still active and capture the direct employer URL if available.",
            "- Tailor `resume.md` to the role priorities above.",
            "- Tailor `cover_letter.md` around one or two strongest proof points.",
            "- Export recruiter-facing PDFs after review.",
            "- Submit manually through the employer or LinkedIn application flow.",
            "- Update this file with date submitted, contact, and next step.",
            "",
            "## Process",
            "- Recruiter / contact:",
            "- Submitted on:",
            "- Next step:",
            "- Deadline:",
            "",
        ]
    )


def _render_resume_md(
    brief: CareerBrief,
    *,
    source_url: str,
    tags: list[str],
) -> str:
    yaml_tags = "\n".join(
        f"  - {tag}" for tag in _unique_tags(["resume", "draft", *tags[:5]])
    )
    priorities = ", ".join(brief.query_terms[:10]) or "tailor to the posting"
    gaps = ", ".join(brief.uncovered_terms[:6]) or "none noted yet"

    evidence_sections: list[str] = []
    for match in brief.supporting_docs[:5]:
        overlap = ", ".join(match.overlap_terms) or "see brief.md"
        evidence_sections.extend(
            [
                f"### {match.title}",
                f"- Why it matters: overlaps on {overlap}.",
                f"- Source: `{match.rel_path}`",
                "",
            ]
        )

    if not evidence_sections:
        evidence_sections.extend(
            [
                "### Add role-specific proof points",
                "- Pull the strongest quantified accomplishments into this resume.",
                "- Use `brief.md` to choose the most relevant stories and skills.",
                "",
            ]
        )

    source_hint = source_url or "Add the direct employer URL if you have it."

    return "\n".join(
        [
            "---",
            f"title: Resume — {brief.role or brief.target_title}",
            "kind: resume",
            f"company: {brief.company}",
            f"role: {brief.role}",
            "status: draft",
            "tags:",
            yaml_tags,
            "---",
            "# Your Name",
            "",
            "City, ST | email@example.com | linkedin.com/in/your-profile | github.com/your-handle",
            "",
            f"## {brief.role or brief.target_title}",
            "",
            f"Draft a concise role summary for {brief.company}. Prioritize these themes: {priorities}.",
            "",
            "## Targeted Highlights",
            "",
            "- Replace this section with 3-5 bullets that directly map to the job priorities.",
            f"- Use quantified outcomes wherever possible. Source URL: {source_hint}",
            f"- If needed, address likely gaps directly: {gaps}.",
            "",
            "## Evidence To Pull Forward",
            "",
            *evidence_sections,
            "## Final Pass Checklist",
            "",
            "- Keep this to one page if possible.",
            "- Lead with the most relevant accomplishments for this exact role.",
            "- Remove drafting notes before exporting the final PDF.",
            "",
        ]
    )


def _render_cover_letter_md(
    brief: CareerBrief,
    *,
    source_url: str,
) -> str:
    evidence = _top_evidence_sentences(brief)
    priorities = ", ".join(brief.query_terms[:6]) or "the role priorities"
    source_hint = source_url or "Add the direct employer URL if available."

    return "\n".join(
        [
            "---",
            f"title: Cover Letter — {brief.role or brief.target_title}",
            "kind: cover_letter",
            f"company: {brief.company}",
            f"role: {brief.role}",
            "status: draft",
            "tags:",
            "  - cover-letter",
            "  - draft",
            "---",
            "Your Name",
            "City, ST | email@example.com | phone | linkedin.com/in/your-profile",
            "",
            f"Hiring Team\n{brief.company}",
            "",
            "Dear Hiring Team,",
            "",
            f"I'm excited to apply for the {brief.role or brief.target_title} role at {brief.company}. "
            f"This draft is a starting point for a manual, role-specific application based on the posting at {source_hint}.",
            "",
            f"The role appears to prioritize {priorities}. The strongest evidence I should emphasize includes {evidence}.",
            "",
            "In the final version, connect those proof points to the team's needs, keep the tone direct, and end with a clear reason for wanting this role specifically.",
            "",
            "Sincerely,",
            "",
            "Your Name",
            "",
        ]
    )


def _render_notes_md(
    brief: CareerBrief,
    *,
    source_url: str,
    is_stub: bool,
) -> str:
    source_line = source_url or "Capture the direct employer application URL here."
    stub_line = "yes" if is_stub else "no"

    return "\n".join(
        [
            "---",
            f"title: Notes — {brief.role or brief.target_title}",
            "kind: job_note",
            f"company: {brief.company}",
            f"role: {brief.role}",
            "status: active",
            "tags:",
            "  - notes",
            "  - application",
            "  - compliance",
            "---",
            "# Notes",
            "",
            "## Source",
            f"- Posting: `{brief.target_rel_path}`",
            f"- URL: {source_line}",
            f"- Imported stub: {stub_line}",
            "",
            "## TOS-Compliant Update Workflow",
            "- Keep manually captured job links under `URLS:` in `linkedin-posts-raw.yml`.",
            "- Comment out expired links with `#` instead of deleting them when you want to keep history.",
            "- Run `uv run careeros career find import-url --from-file linkedin-posts-raw.yml`.",
            "- Prefer direct employer ATS links when available, especially for final submission.",
            "- Submit applications manually; do not automate form filling or submission.",
            "",
            "## Research",
            "- Team / product:",
            "- Hiring manager:",
            "- Referral:",
            "- Compensation / level:",
            "- Questions to ask:",
            "",
        ]
    )


def _render_supporting_docs(brief: CareerBrief) -> list[str]:
    if not brief.supporting_docs:
        return [
            "- No supporting evidence surfaced yet. Review `brief.md` and your profile docs manually."
        ]

    lines: list[str] = []
    for match in brief.supporting_docs[:6]:
        overlap = ", ".join(match.overlap_terms) or "see brief.md"
        lines.append(
            f"- {match.title} (`{match.kind}`) — overlap: {overlap} | `{match.rel_path}`"
        )
    return lines


def _top_evidence_sentences(brief: CareerBrief) -> str:
    if not brief.supporting_docs:
        return "the strongest relevant accomplishments surfaced in `brief.md`"

    titles = [match.title for match in brief.supporting_docs[:3]]
    if len(titles) == 1:
        return titles[0]
    if len(titles) == 2:
        return f"{titles[0]} and {titles[1]}"
    return f"{titles[0]}, {titles[1]}, and {titles[2]}"


def _unique_tags(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for tag in tags:
        normalised = tag.strip().lower()
        if not normalised or normalised in seen:
            continue
        seen.add(normalised)
        ordered.append(normalised)
    return ordered
