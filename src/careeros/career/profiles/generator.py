"""Generate profile variant data from the career database.

Reads documents from CareerStore, applies a ProfileLens to reframe
the content, and outputs structured data suitable for the comparison
HTML template or JSON export.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from .lenses import LENSES, ExperienceReframe, ProfileLens

if TYPE_CHECKING:
    from ..store import CareerStore


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_profiles(
    store: CareerStore,
    *,
    lens_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Generate profile variant data for the given lenses (or all).

    Returns a list of dicts matching the PROFILES JS schema used by
    the comparison HTML template.
    """
    lenses = LENSES
    if lens_ids:
        id_set = set(lens_ids)
        lenses = [x for x in LENSES if x.id in id_set]

    return [_build_profile(store, lens) for lens in lenses]


def generate_profiles_json(
    store: CareerStore,
    *,
    lens_ids: list[str] | None = None,
) -> str:
    """Generate profile data as a JSON string."""
    profiles = generate_profiles(store, lens_ids=lens_ids)
    return json.dumps(profiles, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Profile builder
# ---------------------------------------------------------------------------


def _build_profile(store: CareerStore, lens: ProfileLens) -> dict[str, Any]:
    """Build one profile variant from the store + lens."""
    experiences = _build_experiences(store, lens)
    metrics = _build_metrics(store, lens)
    education = _build_education(store, lens)

    return {
        "id": lens.id,
        "name": lens.name,
        "color": lens.color,
        "filename": lens.filename,
        "bestFor": lens.best_for,
        "headline": lens.headline,
        "location": "San Diego, CA",
        "summary": lens.summary,
        "metrics": metrics,
        "experience": experiences,
        "skills": {
            "emphasized": list(lens.skills_emphasized),
            "other": list(lens.skills_other),
        },
        "education": education,
    }


# ---------------------------------------------------------------------------
# Experience building
# ---------------------------------------------------------------------------


def _build_experiences(store: CareerStore, lens: ProfileLens) -> list[dict[str, Any]]:
    """Build experience entries, applying lens reframe rules."""
    docs = store.list_documents(kind="experience", limit=100)
    accomplishments = store.list_documents(kind="accomplishment", limit=100)

    # Group docs by normalized company
    company_groups: dict[str, list[dict[str, Any]]] = {}
    for doc in docs:
        company = str(doc.get("company", "")).strip()
        if not company:
            continue
        key = company.lower()
        company_groups.setdefault(key, []).append(doc)

    # Group accomplishments by company
    acc_by_company: dict[str, list[dict[str, Any]]] = {}
    for doc in accomplishments:
        company = str(doc.get("company", "")).strip()
        key = company.lower() if company else "__general__"
        acc_by_company.setdefault(key, []).append(doc)

    experiences: list[dict[str, Any]] = []

    # Process in a sensible order (most recent / most relevant first)
    processed_companies: set[str] = set()
    priority_order = ["shipbob", "coyote", "rar"]

    for prefix in priority_order:
        for key in sorted(company_groups.keys()):
            if prefix in key and key not in processed_companies:
                reframe = _find_reframe(lens, key)
                group = company_groups[key]
                accs = acc_by_company.get(key, [])

                if reframe and reframe.consolidate:
                    exp = _build_consolidated(group, accs, reframe, lens)
                    experiences.append(exp)
                else:
                    for doc in group:
                        exp = _build_single(doc, accs, reframe, lens)
                        experiences.append(exp)
                        accs = []  # only attach accs to first role

                processed_companies.add(key)

    # Remaining companies
    for key, group in company_groups.items():
        if key in processed_companies:
            continue
        reframe = _find_reframe(lens, key)
        accs = acc_by_company.get(key, [])
        for doc in group:
            experiences.append(_build_single(doc, accs, reframe, lens))
            accs = []

    return experiences


def _find_reframe(lens: ProfileLens, company_key: str) -> ExperienceReframe | None:
    for r in lens.experience_reframes:
        if r.company_match.lower() in company_key:
            return r
    return None


def _build_consolidated(
    docs: list[dict[str, Any]],
    accomplishments: list[dict[str, Any]],
    reframe: ExperienceReframe,
    lens: ProfileLens,
) -> dict[str, Any]:
    """Merge multiple roles at one company into a single entry."""
    if not docs:
        return {"title": "", "company": "", "bullets": []}

    # Use first doc for company info, collect all bullets
    first = docs[0]
    company = reframe.company_label or str(first.get("company", ""))
    title = reframe.title_override or str(first.get("role", ""))

    # Date range from earliest to latest
    dates = _extract_date_range(docs)
    company_line = f"{company} · {dates}" if dates else company

    bullets = []
    for doc in docs:
        bullets.extend(_extract_bullets(doc, lens.bullet_style))

    # Add accomplishment bullets
    for acc in accomplishments:
        bullets.extend(_extract_bullets(acc, lens.bullet_style))

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for b in bullets:
        normalized = b.lower().strip()[:80]
        if normalized not in seen:
            seen.add(normalized)
            unique.append(b)

    return {
        "title": title,
        "company": company_line,
        "bullets": unique[:12],
    }


def _build_single(
    doc: dict[str, Any],
    accomplishments: list[dict[str, Any]],
    reframe: ExperienceReframe | None,
    lens: ProfileLens,
) -> dict[str, Any]:
    """Build a single experience entry."""
    company = str(doc.get("company", ""))
    role = str(doc.get("role", "") or doc.get("title", ""))
    title = role
    company_label = company

    if reframe:
        if reframe.title_override:
            title = reframe.title_override
        if reframe.company_label:
            company_label = reframe.company_label

    # Extract dates from metadata
    metadata = doc.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}

    start = str(metadata.get("start", ""))
    end = str(metadata.get("end", ""))
    date_str = _format_dates(start, end)
    company_line = f"{company_label} · {date_str}" if date_str else company_label

    bullets = _extract_bullets(doc, lens.bullet_style)
    for acc in accomplishments:
        bullets.extend(_extract_bullets(acc, lens.bullet_style))

    return {
        "title": title,
        "company": company_line,
        "bullets": bullets[:10],
    }


# ---------------------------------------------------------------------------
# Bullet extraction
# ---------------------------------------------------------------------------


def _extract_bullets(doc: dict[str, Any], style: str) -> list[str]:
    """Extract bullet points from a document body."""
    body = str(doc.get("body", "")).strip()
    if not body:
        return []

    lines = body.splitlines()
    bullets: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Skip headings
        if stripped.startswith("#"):
            continue
        # Remove bullet markers
        if stripped.startswith(("- ", "* ", "• ")):
            stripped = stripped[2:].strip()
        if not stripped or len(stripped) < 10:
            continue
        bullets.append(stripped)

    return bullets


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def _build_metrics(store: CareerStore, lens: ProfileLens) -> list[dict[str, str]]:
    """Compute metrics from the store based on lens hints."""
    results: list[dict[str, str]] = []

    for label, hint in lens.metrics:
        if hint.startswith("static:"):
            value = hint[7:]
        elif hint == "years_experience":
            value = "10+"
        elif hint == "ml_services":
            value = "25+"
        elif hint == "skill_count":
            skills = store.list_documents(kind="skill", limit=500)
            value = str(len(skills))
        elif hint == "experience_count":
            exps = store.list_documents(kind="experience", limit=100)
            value = str(len(exps))
        elif hint == "accomplishment_count":
            accs = store.list_documents(kind="accomplishment", limit=200)
            value = str(len(accs))
        elif hint == "story_count":
            stories = store.list_documents(kind="story", limit=200)
            value = str(len(stories))
        else:
            value = "—"

        results.append({"num": value, "label": label})

    return results


# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------


def _build_education(store: CareerStore, lens: ProfileLens) -> dict[str, str]:
    """Build education entry from store + lens override."""
    docs = store.list_documents(kind="education", limit=5)
    school = str(docs[0].get("title", "")) if docs else "Lake Forest College"

    return {
        "school": school,
        "detail": lens.education_detail or "B.A. Economics & Mathematics · 2014",
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_date_range(docs: list[dict[str, Any]]) -> str:
    """Try to extract a date range from a group of docs."""
    # For now return empty — dates aren't reliably in frontmatter yet
    return ""


def _format_dates(start: str, end: str) -> str:
    if start and end:
        return f"{start} – {end}"
    if start:
        return f"{start} – Present"
    return ""
