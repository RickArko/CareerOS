"""Content selection for tailored job application sites."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from careeros.career.briefing import build_brief

from .models import (
    JobSiteData,
    SiteAlignment,
    SiteEducation,
    SiteExperience,
    SiteExperienceGroup,
    SiteMetric,
    SiteProject,
    SiteSkill,
    SiteStackCategory,
)

if TYPE_CHECKING:
    from careeros.career.models import BriefMatch
    from careeros.career.store import CareerStore

_BULLET_RE = re.compile(r"^\s*[-*]\s+", re.MULTILINE)
_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*$")

# Sections inside experience/accomplishment docs whose *content* is emitted
# as bullets. Anything else is skipped. Key = lowercased heading prefix.
_EMIT_SECTIONS = {
    "work",
    "impact",
    "ai/data leadership",
    "platform",
    "data engineering",
    "technical leadership",
    "ml systems",
}
# Sections that terminate bullet emission entirely.
_STOP_SECTIONS = {
    "reuse ideas",
    "why it matters",
    "situation",
    "description",
    "evidence",
}

# Lines that leak from accomplishment docs and should be skipped.
_META_PREFIXES = (
    "resume bullet:",
    "interview story:",
    "cover letter proof",
    "baseline:",
    "action:",
    "result:",
)

# Stack categories keyed by lowercased skill name. Order of categories
# matters: the first matching category wins. Skills that don't match any
# rule fall into "Other" and are suppressed from the stack grid.
_STACK_CATEGORIES: list[tuple[str, list[str]]] = [
    (
        "Platform",
        [
            "databricks",
            "unity catalog",
            "delta lake",
            "dabs",
            "databricks asset bundles",
            "dlt",
            "delta live tables",
            "workflows",
            "pyspark",
            "spark",
            "databricks sql",
            "dbt",
            "duckdb",
            "snowflake",
            "bigquery",
            "redshift",
        ],
    ),
    (
        "Cloud & DevOps",
        [
            "aws",
            "azure",
            "gcp",
            "s3",
            "ec2",
            "aks",
            "eks",
            "gke",
            "docker",
            "helm",
            "kubernetes",
            "k8s",
            "github actions",
            "gitlab ci",
            "circleci",
            "ci/cd",
            "github-actions",
            "cicd",
        ],
    ),
    (
        "Languages",
        [
            "python",
            "sql",
            "bash",
            "shell",
            "go",
            "rust",
            "typescript",
            "javascript",
            "fastapi",
            "streamlit",
            "polars",
            "pandas",
            "numpy",
            "scala",
            "java",
        ],
    ),
    (
        "Infrastructure-as-Code",
        [
            "terraform",
            "pulumi",
            "cdk",
            "cloudformation",
            "docker compose",
            "helm charts",
            "ansible",
            "nix",
        ],
    ),
    (
        "Data Engineering",
        [
            "delta lake optimization",
            "etl",
            "elt",
            "pipelines",
            "pipeline",
            "schema modeling",
            "schema design",
            "data quality",
            "cost monitoring",
            "data governance",
            "lineage",
            "sqlglot",
        ],
    ),
    (
        "ML / AI",
        [
            "lightgbm",
            "xgboost",
            "catboost",
            "prophet",
            "autogluon",
            "mlflow",
            "pytorch",
            "tensorflow",
            "scikit-learn",
            "sklearn",
            "hierarchical forecasting",
            "forecasting",
            "production-ml",
            "artificial-intelligence-ai",
            "machine-learning",
            "prediction",
            "huggingface",
            "transformers",
        ],
    ),
]


def select_site_content(
    store: CareerStore,
    posting_path: Path,
    *,
    resume_path: Path | None = None,
    max_experiences: int = 4,
    max_projects: int = 6,
    max_skills: int = 24,
) -> JobSiteData:
    """Select and shape career content for a job site."""

    resolved = posting_path.expanduser().resolve()
    brief = build_brief(store, resolved, limit=30)
    posting_doc = store.get_document(str(resolved))

    company = brief.company
    role = brief.role

    experiences: list[SiteExperience] = []
    accomplishment_highlights: dict[str, list[str]] = {}
    skills: list[SiteSkill] = []
    summary_parts: list[str] = []

    for match in brief.supporting_docs:
        if match.kind == "experience":
            doc = store.get_document(match.path)
            if doc is not None and str(doc.get("status", "")) == "superseded":
                continue
            exp = _match_to_experience(store, match)
            if exp is not None:
                experiences.append(exp)
        elif match.kind == "accomplishment":
            highlights = _extract_highlights(store, match)
            key = match.company or "__general__"
            accomplishment_highlights.setdefault(key, []).extend(highlights)
        elif match.kind == "skill":
            skills.append(SiteSkill(name=match.title))
        elif match.kind in ("story", "profile"):
            if not summary_parts:
                doc = store.get_document(match.path)
                if doc is not None:
                    body = str(doc.get("body", "")).strip()
                    for line in body.splitlines():
                        stripped = line.strip()
                        if (
                            stripped
                            and not _HEADING_RE.match(stripped)
                            and not stripped.startswith("---")
                            and not stripped.startswith("**")
                            and len(stripped) > 40
                        ):
                            summary_parts.append(stripped)
                            break

    experiences = _merge_accomplishments(experiences, accomplishment_highlights)
    experiences = experiences[:max_experiences]
    projects = _collect_projects(store, max_projects)
    skills = skills[:max_skills]

    summary = " ".join(summary_parts) if summary_parts else ""

    education = _collect_education(store)
    primary_tags, secondary_tags = _build_tag_cloud(posting_doc, skills)
    stack = _build_stack(skills, primary_tags + secondary_tags)

    # Optional per-job sidecar overrides (metrics, alignments, stack, education).
    extras = _load_site_extras(resolved.parent)
    metrics = extras.get("metrics", [])
    alignments = extras.get("alignments", [])
    if extras.get("stack"):
        stack = extras["stack"]
    if extras.get("education"):
        education = extras["education"]

    return JobSiteData(
        company=company,
        role=role,
        summary=summary,
        experiences=experiences,
        projects=projects[:max_projects],
        skills=skills,
        resume_path=resume_path,
        metrics=metrics,
        alignments=alignments,
        stack=stack,
        education=education,
        primary_tags=primary_tags,
        secondary_tags=secondary_tags,
    )


# ----------------------------------------------------------------------
# Experience extraction (grouped bullets + context)
# ----------------------------------------------------------------------


def _match_to_experience(
    store: CareerStore,
    match: BriefMatch,
) -> SiteExperience | None:
    doc = store.get_document(match.path)
    if doc is None:
        return None

    metadata = doc.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}

    body = str(doc.get("body", ""))
    groups = _extract_body_groups(body)
    flat = [b for g in groups for b in g.bullets]
    context = _extract_situation(body)

    return SiteExperience(
        company=match.company or str(doc.get("company", "")),
        role=match.role or str(doc.get("role", "")),
        start=str(metadata.get("start", "")),
        end=str(metadata.get("end", "")),
        highlights=flat,
        location=str(metadata.get("location", "")),
        context=context,
        groups=groups,
    )


def _extract_body_groups(body: str) -> list[SiteExperienceGroup]:
    """Walk headings in an experience body, grouping bullets under each."""

    lines = body.splitlines()
    groups: list[SiteExperienceGroup] = []
    # Pretty labels keyed by lowercased heading prefix.
    pretty = {
        "work": "Work",
        "impact": "Impact",
        "ai/data leadership": "AI / Data Leadership",
        "platform": "Platform & Infrastructure",
        "data engineering": "Data Engineering & Tooling",
        "technical leadership": "Technical Leadership",
        "ml systems": "ML Systems",
    }

    # Default to emitting under an unnamed group so bodies without headings
    # still produce highlights (matches legacy behavior).
    current_label: str = ""
    current_bullets: list[str] = []
    emit = True

    def flush() -> None:
        nonlocal current_bullets
        if current_bullets:
            groups.append(
                SiteExperienceGroup(label=current_label, bullets=list(current_bullets))
            )
        current_bullets = []

    for raw in lines:
        stripped = raw.strip()
        m = _HEADING_RE.match(stripped)
        if m:
            heading = m.group(2).strip().lower()
            if any(heading.startswith(s) for s in _STOP_SECTIONS):
                flush()
                emit = False
                continue
            matched = next(
                (prefix for prefix in _EMIT_SECTIONS if heading.startswith(prefix)),
                None,
            )
            if matched is not None:
                flush()
                current_label = pretty.get(matched, m.group(2).strip())
                emit = True
            else:
                flush()
                emit = False
            continue

        if not emit:
            continue

        cleaned = _BULLET_RE.sub("", stripped).strip()
        if not cleaned:
            continue
        if cleaned.lower().startswith(_META_PREFIXES):
            continue
        current_bullets.append(cleaned)

    flush()
    return groups


def _extract_situation(body: str) -> str:
    """Return the first substantive paragraph under a Situation heading, if any."""

    lines = body.splitlines()
    in_situation = False
    for raw in lines:
        stripped = raw.strip()
        m = _HEADING_RE.match(stripped)
        if m:
            in_situation = m.group(2).strip().lower().startswith("situation")
            continue
        if not in_situation:
            continue
        if stripped and not stripped.startswith("-") and not stripped.startswith("*"):
            return stripped
    return ""


def _extract_highlights(store: CareerStore, match: BriefMatch) -> list[str]:
    """Pull bullet-point highlights from a matched document's body (flat)."""

    doc = store.get_document(match.path)
    if doc is None:
        return []
    groups = _extract_body_groups(str(doc.get("body", "")))
    return [b for g in groups for b in g.bullets]


def _merge_accomplishments(
    experiences: list[SiteExperience],
    accomplishment_highlights: dict[str, list[str]],
) -> list[SiteExperience]:
    if not accomplishment_highlights:
        return experiences

    merged: list[SiteExperience] = []
    for exp in experiences:
        extra = list(accomplishment_highlights.get(exp.company, []))
        extra += accomplishment_highlights.get("__general__", [])
        if extra:
            new_groups = list(exp.groups)
            new_groups.append(
                SiteExperienceGroup(label="Selected Accomplishments", bullets=extra)
            )
            exp = SiteExperience(
                company=exp.company,
                role=exp.role,
                start=exp.start,
                end=exp.end,
                highlights=list(exp.highlights) + extra,
                location=exp.location,
                context=exp.context,
                groups=new_groups,
            )
        merged.append(exp)
    return merged


# ----------------------------------------------------------------------
# Projects, education, stack, tags
# ----------------------------------------------------------------------


def _collect_projects(store: CareerStore, limit: int) -> list[SiteProject]:
    docs = store.list_documents(kind="project", limit=limit)
    projects: list[SiteProject] = []
    for doc in docs:
        metadata = doc.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        projects.append(
            SiteProject(
                name=str(doc.get("title", "")),
                description=str(doc.get("body", "")).split("\n", 1)[0].strip(),
                url=str(metadata.get("url", "")),
                tech_tags=list(doc.get("tags", [])),
            )
        )
    return projects


def _collect_education(store: CareerStore) -> list[SiteEducation]:
    docs = store.list_documents(kind="education", limit=10)
    education: list[SiteEducation] = []
    for doc in docs:
        metadata = doc.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        school = str(doc.get("title", "")).strip()
        # Detail = degree line + period if available; else fall back to first
        # non-heading line of body.
        body = str(doc.get("body", ""))
        detail_parts: list[str] = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            # Strip bold markers.
            stripped = stripped.replace("**", "").strip()
            if stripped.lower().startswith("period:"):
                detail_parts.append(stripped.split(":", 1)[1].strip())
                continue
            if not detail_parts and len(stripped) < 120:
                detail_parts.append(stripped)
                if len(detail_parts) >= 2:
                    break
        detail = " · ".join(detail_parts) if detail_parts else ""
        if school:
            education.append(SiteEducation(school=school, detail=detail))
    return education


def _build_tag_cloud(
    posting_doc: dict | None,
    skills: list[SiteSkill],
) -> tuple[list[str], list[str]]:
    """Split the job's tags from skills into primary + secondary tag rows."""

    posting_tags: list[str] = []
    if posting_doc is not None:
        posting_tags = [
            str(t).strip() for t in posting_doc.get("tags", []) if str(t).strip()
        ]

    primary = [_prettify_tag(t) for t in posting_tags[:6]]
    primary_lower = {p.lower() for p in primary}

    secondary: list[str] = []
    for sk in skills:
        # Skill names come from the doc's `title` frontmatter and are already
        # display-ready; only run the prettifier on lowercase-hyphenated forms
        # (which the briefing engine occasionally emits as a fallback).
        if sk.name == sk.name.lower() and ("-" in sk.name or "_" in sk.name):
            name = _prettify_tag(sk.name)
        else:
            name = sk.name
        if name.lower() in primary_lower:
            continue
        if name in secondary:
            continue
        secondary.append(name)
        if len(secondary) >= 18:
            break
    return primary, secondary


def _prettify_tag(tag: str) -> str:
    """Convert a lowercase-hyphenated tag to a readable display form."""

    mapping = {
        "databricks": "Databricks",
        "unity-catalog": "Unity Catalog",
        "delta-lake": "Delta Lake",
        "pyspark": "PySpark",
        "data-platform": "Data Platform",
        "etl": "ETL/ELT Pipelines",
        "aws": "AWS",
        "azure": "Azure",
        "terraform": "Terraform",
        "data-governance": "Data Governance",
        "technical-leadership": "Technical Leadership",
        "python": "Python",
        "sql": "SQL",
        "dbt": "dbt",
        "docker": "Docker",
        "fastapi": "FastAPI",
        "ci/cd": "CI/CD",
        "cicd": "CI/CD",
        "github-actions": "GitHub Actions",
        "mlflow": "MLflow",
        "forecasting": "Forecasting",
        "lightgbm": "LightGBM",
        "production-ml": "Production ML",
    }
    lower = tag.lower().strip()
    if lower in mapping:
        return mapping[lower]
    # Fallback: title-case hyphenated terms.
    return " ".join(part.capitalize() for part in re.split(r"[-_\s]+", tag))


def _build_stack(
    skills: list[SiteSkill],
    already_tagged: list[str],
) -> list[SiteStackCategory]:
    """Auto-categorize skills into the stack grid rows."""

    seen: set[str] = set()
    buckets: dict[str, list[str]] = {}

    def push(label: str, display: str) -> None:
        key = display.lower()
        if key in seen:
            return
        seen.add(key)
        buckets.setdefault(label, []).append(display)

    names = [sk.name for sk in skills]
    # Also include the "already tagged" display names so the stack reflects
    # posting tags + top skills rather than ONLY supporting-doc skill hits.
    names = list(dict.fromkeys(already_tagged + names))

    for name in names:
        lower = name.lower().strip()
        if not lower:
            continue
        category = _match_stack_category(lower)
        if category is None:
            continue
        display = _prettify_stack_item(name)
        push(category, display)

    rows: list[SiteStackCategory] = []
    for label, _keys in _STACK_CATEGORIES:
        items = buckets.get(label)
        if items:
            rows.append(SiteStackCategory(label=label, items=items))
    return rows


def _match_stack_category(lower_name: str) -> str | None:
    for label, keywords in _STACK_CATEGORIES:
        for kw in keywords:
            if kw == lower_name or kw in lower_name:
                return label
    return None


def _prettify_stack_item(name: str) -> str:
    pretty = _prettify_tag(name)
    # Compact common multi-word forms.
    substitutions = {
        "Hierarchical Forecasting": "Hierarchical Forecasting",
        "Amazon Web Services Aws": "AWS",
        "Azure Kubernetes Service Aks": "AKS",
        "Application Programming Interfaces Api": "APIs",
        "Continuous Integrationcontinuous Deployment Cicd": "CI/CD",
    }
    return substitutions.get(pretty, pretty)


# ----------------------------------------------------------------------
# Optional sidecar: site-extras.md
# ----------------------------------------------------------------------


def _load_site_extras(folder: Path) -> dict[str, object]:
    """Parse an optional per-job `site-extras.md` sidecar for custom sections.

    Recognized headings:
      - ``## Metrics`` with ``- NUM | LABEL`` bullets
      - ``## Alignments`` with ``### Need`` followed by paragraph proof
      - ``## Stack`` with ``### Category`` followed by ``item · item · item``
      - ``## Education`` with ``- School | Detail`` bullets
    """

    extras_path = folder / "site-extras.md"
    if not extras_path.exists():
        return {}
    try:
        text = extras_path.read_text(encoding="utf-8")
    except OSError:
        return {}

    # Strip frontmatter if present.
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end >= 0:
            text = text[end + 4 :]

    sections = _split_md_sections(text, level=2)

    out: dict[str, object] = {}
    if "metrics" in sections:
        out["metrics"] = _parse_metrics(sections["metrics"])
    if "alignments" in sections:
        out["alignments"] = _parse_alignments(sections["alignments"])
    if "stack" in sections:
        out["stack"] = _parse_stack(sections["stack"])
    if "education" in sections:
        out["education"] = _parse_education(sections["education"])
    return out


def _split_md_sections(text: str, *, level: int) -> dict[str, str]:
    """Split markdown by headings at the given level, returning lowered-name → body."""

    pattern = re.compile(rf"^{'#' * level}\s+(.+?)\s*$", re.MULTILINE)
    sections: dict[str, str] = {}
    matches = list(pattern.finditer(text))
    for idx, m in enumerate(matches):
        name = m.group(1).strip().lower()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sections[name] = text[start:end].strip()
    return sections


def _parse_metrics(block: str) -> list[SiteMetric]:
    metrics: list[SiteMetric] = []
    for line in block.splitlines():
        stripped = _BULLET_RE.sub("", line.strip()).strip()
        if not stripped or "|" not in stripped:
            continue
        num, label = (part.strip() for part in stripped.split("|", 1))
        if num and label:
            metrics.append(SiteMetric(num=num, label=label))
    return metrics


def _parse_alignments(block: str) -> list[SiteAlignment]:
    subsections = _split_md_sections(block, level=3)
    alignments: list[SiteAlignment] = []
    # Preserve order by re-scanning headings.
    for name in [
        m.group(1).strip()
        for m in re.finditer(r"^###\s+(.+?)\s*$", block, re.MULTILINE)
    ]:
        proof = subsections.get(name.lower(), "").strip()
        if name and proof:
            alignments.append(SiteAlignment(need=name, proof=proof))
    return alignments


def _parse_stack(block: str) -> list[SiteStackCategory]:
    subsections = _split_md_sections(block, level=3)
    stack: list[SiteStackCategory] = []
    for name in [
        m.group(1).strip()
        for m in re.finditer(r"^###\s+(.+?)\s*$", block, re.MULTILINE)
    ]:
        body = subsections.get(name.lower(), "").strip()
        if not body:
            continue
        items = [
            part.strip() for part in re.split(r"\s*[·•]\s*|\n", body) if part.strip()
        ]
        if items:
            stack.append(SiteStackCategory(label=name, items=items))
    return stack


def _parse_education(block: str) -> list[SiteEducation]:
    education: list[SiteEducation] = []
    for line in block.splitlines():
        stripped = _BULLET_RE.sub("", line.strip()).strip()
        if not stripped or "|" not in stripped:
            continue
        school, detail = (part.strip() for part in stripped.split("|", 1))
        if school:
            education.append(SiteEducation(school=school, detail=detail))
    return education
