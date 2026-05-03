"""Map LinkedIn profile data to CareerOS markdown documents."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from careeros.config import owner_dir

if TYPE_CHECKING:
    from .parser import LinkedInProfile


def map_profile(
    profile: LinkedInProfile,
    root: Path,
    *,
    mode: str = "skip",
) -> list[Path]:
    """Write LinkedIn data as markdown files under *root*.

    Parameters
    ----------
    profile:
        Parsed LinkedIn export data.
    root:
        The ``db/`` workspace root (e.g. ``Path("db")``).
    mode:
        ``"skip"`` (default) — do not overwrite existing files.
        ``"overwrite"`` — always write, even if the file exists.

    Returns
    -------
    list[Path]
        Paths of files actually written.
    """
    root = Path(root).expanduser().resolve()
    written: list[Path] = []

    written.extend(_write_profile_doc(profile, root, mode))
    written.extend(_write_positions(profile, root, mode))
    written.extend(_write_skills(profile, root, mode))
    written.extend(_write_recommendations(profile, root, mode))
    written.extend(_write_education(profile, root, mode))
    written.extend(_write_certifications(profile, root, mode))

    return written


# ---------------------------------------------------------------------------
# Individual mappers
# ---------------------------------------------------------------------------


def _write_profile_doc(profile: LinkedInProfile, root: Path, mode: str) -> list[Path]:
    if not profile.headline and not profile.summary:
        return []

    tags = ["linkedin"]
    if profile.industry:
        tags.append(_slugify(profile.industry))

    lines = [
        "---",
        f"title: {profile.full_name} LinkedIn Profile",
        "kind: profile",
        "source: linkedin",
        "tags:",
        *[f"  - {t}" for t in tags],
        "---",
        f"# {profile.full_name}",
        "",
    ]
    if profile.headline:
        lines += [f"**{profile.headline}**", ""]
    if profile.location:
        lines += [f"Location: {profile.location}", ""]
    if profile.industry:
        lines += [f"Industry: {profile.industry}", ""]
    if profile.summary:
        lines += ["## Summary", "", profile.summary, ""]

    path = owner_dir(root) / "linkedin-profile.md"
    return _write_file(path, "\n".join(lines), mode)


def _write_positions(profile: LinkedInProfile, root: Path, mode: str) -> list[Path]:
    written: list[Path] = []
    for pos in profile.positions:
        company_slug = _slugify(pos.company)
        role_slug = _slugify(pos.title)
        if not company_slug:
            continue

        filename = (
            f"{company_slug}-{role_slug}.md" if role_slug else f"{company_slug}.md"
        )
        date_range = _format_date_range(pos.started_on, pos.finished_on)

        tags = ["linkedin"]
        if pos.location:
            tags.append(_slugify(pos.location))

        lines = [
            "---",
            f"title: {pos.title} at {pos.company}",
            "kind: experience",
            f"company: {pos.company}",
            f"role: {pos.title}",
            "status: linkedin_import",
            "tags:",
            *[f"  - {t}" for t in tags],
            "---",
        ]

        if date_range:
            lines += [f"# {pos.title} — {pos.company} ({date_range})", ""]
        else:
            lines += [f"# {pos.title} — {pos.company}", ""]

        if pos.description:
            lines += ["## Description", "", pos.description, ""]
        if pos.location:
            lines += [f"Location: {pos.location}", ""]

        path = owner_dir(root) / "experience" / filename
        written.extend(_write_file(path, "\n".join(lines), mode))

    return written


def _write_skills(profile: LinkedInProfile, root: Path, mode: str) -> list[Path]:
    # Count endorsements per skill
    endorsement_counts: Counter[str] = Counter()
    for e in profile.endorsements:
        endorsement_counts[e.skill_name] += 1

    written: list[Path] = []
    for skill in profile.skills:
        slug = _slugify(skill.name)
        if not slug:
            continue

        count = endorsement_counts.get(skill.name, 0)
        lines = [
            "---",
            f"title: {skill.name}",
            "kind: skill",
            "source: linkedin",
            "tags:",
            f"  - {slug}",
            "  - linkedin",
            "---",
            f"# {skill.name}",
            "",
        ]
        if count:
            lines += [f"LinkedIn endorsements: {count}", ""]

        path = owner_dir(root) / "skills" / f"{slug}.md"
        written.extend(_write_file(path, "\n".join(lines), mode))

    return written


def _write_recommendations(
    profile: LinkedInProfile, root: Path, mode: str
) -> list[Path]:
    written: list[Path] = []
    for idx, rec in enumerate(profile.recommendations, start=1):
        if not rec.text:
            continue

        from_name = f"{rec.first_name} {rec.last_name}".strip()
        tags = ["linkedin", "recommendation"]
        if rec.company:
            tags.append(_slugify(rec.company))

        lines = [
            "---",
            f"title: Recommendation from {from_name}",
            "kind: story",
            "source: linkedin",
        ]
        if rec.company:
            lines.append(f"company: {rec.company}")
        if rec.job_title:
            lines.append(f"role: {rec.job_title}")
        lines += [
            "tags:",
            *[f"  - {t}" for t in tags],
            "---",
            f"# Recommendation from {from_name}",
            "",
        ]
        if rec.company or rec.job_title:
            parts = [p for p in [rec.job_title, rec.company] if p]
            lines += [f"*{', '.join(parts)}*", ""]
        if rec.creation_date:
            lines += [f"Date: {rec.creation_date}", ""]

        lines += [rec.text, ""]

        path = owner_dir(root) / "stories" / f"linkedin-rec-{idx}.md"
        written.extend(_write_file(path, "\n".join(lines), mode))

    return written


def _write_education(profile: LinkedInProfile, root: Path, mode: str) -> list[Path]:
    written: list[Path] = []
    edu_dir = owner_dir(root) / "education"

    for edu in profile.education:
        slug = _slugify(edu.school_name)
        if not slug:
            continue

        date_range = _format_date_range(edu.start_date, edu.end_date)
        tags = ["linkedin", "education"]

        lines = [
            "---",
            f"title: {edu.school_name}",
            "kind: education",
            "source: linkedin",
            "tags:",
            *[f"  - {t}" for t in tags],
            "---",
            f"# {edu.school_name}",
            "",
        ]
        if edu.degree_name:
            lines += [f"**{edu.degree_name}**", ""]
        if date_range:
            lines += [f"Period: {date_range}", ""]
        if edu.notes:
            lines += ["## Notes", "", edu.notes, ""]
        if edu.activities:
            lines += ["## Activities", "", edu.activities, ""]

        path = edu_dir / f"{slug}.md"
        written.extend(_write_file(path, "\n".join(lines), mode))

    return written


def _write_certifications(
    profile: LinkedInProfile, root: Path, mode: str
) -> list[Path]:
    written: list[Path] = []
    for cert in profile.certifications:
        slug = _slugify(cert.name)
        if not slug:
            continue

        tags = ["linkedin", "certification"]
        if cert.authority:
            tags.append(_slugify(cert.authority))

        lines = [
            "---",
            f"title: {cert.name}",
            "kind: skill",
            "source: linkedin",
            "tags:",
            *[f"  - {t}" for t in tags],
            "---",
            f"# {cert.name}",
            "",
        ]
        if cert.authority:
            lines += [f"Issued by: {cert.authority}", ""]
        date_range = _format_date_range(cert.started_on, cert.finished_on)
        if date_range:
            lines += [f"Period: {date_range}", ""]
        if cert.license_number:
            lines += [f"License: {cert.license_number}", ""]
        if cert.url:
            lines += [f"URL: {cert.url}", ""]

        path = owner_dir(root) / "skills" / f"cert-{slug}.md"
        written.extend(_write_file(path, "\n".join(lines), mode))

    return written


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _slugify(text: str) -> str:
    """Convert text to a filesystem-safe lowercase slug."""
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    slug = re.sub(r"[\s_]+", "-", slug)
    return slug.strip("-")


def _format_date_range(start: str, end: str) -> str:
    parts = []
    if start:
        parts.append(start)
    if end:
        parts.append(end)
    elif start:
        parts.append("Present")
    return " — ".join(parts) if parts else ""


def _write_file(path: Path, content: str, mode: str) -> list[Path]:
    """Write content to *path* respecting the import mode."""
    if mode == "skip" and path.exists():
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return [path]
