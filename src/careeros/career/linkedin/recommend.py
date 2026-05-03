"""Generate LinkedIn profile update recommendations from CareerOS content."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from ..store import CareerStore
    from .compare import ProfileComparison
    from .parser import LinkedInProfile


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Recommendation:
    """One actionable suggestion for improving a LinkedIn profile."""

    section: str  # Headline | About | Experience | Skills | Education
    priority: str  # high | medium | low
    action: str  # add | update | remove | enhance
    suggestion: str  # what to do
    source_doc: str = ""  # rel_path of the CareerOS doc backing this
    rationale: str = ""  # why this matters


@dataclass(frozen=True)
class RecommendationReport:
    """Collected recommendations grouped by section."""

    recommendations: list[Recommendation] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.recommendations)

    def by_priority(self, priority: str) -> list[Recommendation]:
        return [r for r in self.recommendations if r.priority == priority]

    def by_section(self, section: str) -> list[Recommendation]:
        return [r for r in self.recommendations if r.section == section]

    @property
    def sections(self) -> list[str]:
        seen: list[str] = []
        for r in self.recommendations:
            if r.section not in seen:
                seen.append(r.section)
        return seen


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def generate_recommendations(
    store: CareerStore,
    comparison: ProfileComparison,
    linkedin: LinkedInProfile,
    root: Path,
) -> RecommendationReport:
    """Analyze comparison results and CareerOS content to produce recommendations."""
    recs: list[Recommendation] = []

    recs.extend(_headline_recs(store, comparison, linkedin))
    recs.extend(_about_recs(store, comparison, linkedin))
    recs.extend(_experience_recs(store, comparison, linkedin))
    recs.extend(_skill_recs(store, comparison))
    recs.extend(_education_recs(comparison))

    # Sort: high → medium → low
    priority_order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: (priority_order.get(r.priority, 3), r.section))

    return RecommendationReport(recommendations=recs)


# ---------------------------------------------------------------------------
# Headline recommendations
# ---------------------------------------------------------------------------


def _headline_recs(
    store: CareerStore,
    comp: ProfileComparison,
    linkedin: LinkedInProfile,
) -> list[Recommendation]:
    recs: list[Recommendation] = []

    # Find positioning doc for headline suggestions
    positioning_docs = [
        doc
        for doc in store.list_documents(kind="profile", limit=50)
        if "positioning" in str(doc.get("title", "")).lower()
        or "positioning" in str(doc.get("rel_path", "")).lower()
    ]

    if positioning_docs and linkedin.headline:
        doc = positioning_docs[0]
        body = str(doc.get("body", ""))
        # Extract core thesis or first substantive line
        thesis = _extract_first_section(body, "core thesis")
        if thesis and thesis.lower() != linkedin.headline.lower():
            recs.append(
                Recommendation(
                    section="Headline",
                    priority="medium",
                    action="update",
                    suggestion=f"Consider updating headline to reflect positioning: {thesis[:120]}",
                    source_doc=str(doc.get("rel_path", "")),
                    rationale="Your positioning doc articulates a stronger narrative than the current headline.",
                )
            )

    if not linkedin.headline:
        recs.append(
            Recommendation(
                section="Headline",
                priority="high",
                action="add",
                suggestion="Add a headline to your LinkedIn profile.",
                rationale="Headline is the most visible field after your name.",
            )
        )

    return recs


# ---------------------------------------------------------------------------
# About / Summary recommendations
# ---------------------------------------------------------------------------


def _about_recs(
    store: CareerStore,
    comp: ProfileComparison,
    linkedin: LinkedInProfile,
) -> list[Recommendation]:
    recs: list[Recommendation] = []

    profile_docs = store.list_documents(kind="profile", limit=50)
    summary_doc = None
    for doc in profile_docs:
        title = str(doc.get("title", "")).lower()
        path = str(doc.get("rel_path", "")).lower()
        if "summary" in title or "career-summary" in path or "profile" in title:
            summary_doc = doc
            break

    if not linkedin.summary:
        recs.append(
            Recommendation(
                section="About",
                priority="high",
                action="add",
                suggestion="Add an About/Summary section to your LinkedIn profile.",
                source_doc=str(summary_doc.get("rel_path", "")) if summary_doc else "",
                rationale="The About section is prime real estate for positioning your narrative.",
            )
        )
    elif summary_doc:
        local_body = str(summary_doc.get("body", ""))
        if len(local_body) > len(linkedin.summary) * 1.5:
            recs.append(
                Recommendation(
                    section="About",
                    priority="medium",
                    action="enhance",
                    suggestion="Your CareerOS profile has richer content than your LinkedIn summary. Consider expanding.",
                    source_doc=str(summary_doc.get("rel_path", "")),
                    rationale="Local profile content is significantly more detailed than LinkedIn.",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Experience recommendations
# ---------------------------------------------------------------------------


def _experience_recs(
    store: CareerStore,
    comp: ProfileComparison,
    linkedin: LinkedInProfile,
) -> list[Recommendation]:
    recs: list[Recommendation] = []

    # Local-only positions → should be on LinkedIn
    for pos in comp.position_diffs:
        if pos.status == "local_only":
            recs.append(
                Recommendation(
                    section="Experience",
                    priority="high",
                    action="add",
                    suggestion=f"Add missing position: {pos.role} at {pos.company}",
                    rationale="This role exists in your CareerOS but not on LinkedIn.",
                )
            )

    # For matched positions, check if accomplishment docs could enhance descriptions
    accomplishment_docs = store.list_documents(kind="accomplishment", limit=100)
    for pos in comp.position_diffs:
        if pos.status != "match":
            continue

        # Find accomplishments for this company
        company_accomplishments = [
            doc
            for doc in accomplishment_docs
            if str(doc.get("company", "")).lower() == pos.company.lower()
        ]
        if not company_accomplishments:
            continue

        # Check if LinkedIn description is thin
        li_pos = _find_linkedin_position(linkedin, pos.company)
        if li_pos and len(li_pos.description) < 100:
            top_acc = company_accomplishments[0]
            recs.append(
                Recommendation(
                    section="Experience",
                    priority="medium",
                    action="enhance",
                    suggestion=(
                        f"Enhance {pos.role} at {pos.company} description "
                        f"with accomplishment evidence ({len(company_accomplishments)} docs available)"
                    ),
                    source_doc=str(top_acc.get("rel_path", "")),
                    rationale="LinkedIn description is brief; you have detailed accomplishment docs to draw from.",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Skill recommendations
# ---------------------------------------------------------------------------


def _skill_recs(
    store: CareerStore,
    comp: ProfileComparison,
) -> list[Recommendation]:
    recs: list[Recommendation] = []

    for diff in comp.skill_diffs:
        if diff.status == "local_only":
            # Find the source doc for this skill
            skill_docs = store.list_documents(kind="skill", limit=200)
            source = ""
            for doc in skill_docs:
                if str(doc.get("title", "")).lower() == diff.field.lower():
                    source = str(doc.get("rel_path", ""))
                    break

            recs.append(
                Recommendation(
                    section="Skills",
                    priority="medium",
                    action="add",
                    suggestion=f"Add skill to LinkedIn: {diff.field}",
                    source_doc=source,
                    rationale="This skill is documented in your CareerOS but missing from LinkedIn.",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Education recommendations
# ---------------------------------------------------------------------------


def _education_recs(comp: ProfileComparison) -> list[Recommendation]:
    recs: list[Recommendation] = []

    for diff in comp.education_diffs:
        if diff.status == "local_only":
            recs.append(
                Recommendation(
                    section="Education",
                    priority="low",
                    action="add",
                    suggestion=f"Add education to LinkedIn: {diff.field}",
                    rationale="This institution is in your CareerOS but not on LinkedIn.",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

_PRIORITY_ICON = {"high": "[!]", "medium": "[~]", "low": "[.]"}


def render_recommendations_markdown(report: RecommendationReport) -> str:
    """Render recommendations as a markdown report."""
    lines = [
        "# LinkedIn Profile Recommendations",
        "",
        f"Total: {report.total} recommendations "
        f"({len(report.by_priority('high'))} high, "
        f"{len(report.by_priority('medium'))} medium, "
        f"{len(report.by_priority('low'))} low)",
        "",
    ]

    for section in report.sections:
        lines += [f"## {section}", ""]
        for rec in report.by_section(section):
            icon = _PRIORITY_ICON.get(rec.priority, "")
            lines.append(f"- {icon} **{rec.action.upper()}**: {rec.suggestion}")
            if rec.source_doc:
                lines.append(f"  - Source: `{rec.source_doc}`")
            if rec.rationale:
                lines.append(f"  - Why: {rec.rationale}")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_first_section(body: str, heading: str) -> str:
    """Extract the first paragraph after a heading match, or first paragraph overall."""
    lines = body.split("\n")
    in_section = False
    for line in lines:
        stripped = line.strip()
        if heading.lower() in stripped.lower() and stripped.startswith("#"):
            in_section = True
            continue
        if in_section and stripped and not stripped.startswith("#"):
            return stripped.lstrip("- ").strip()
        if in_section and stripped.startswith("#"):
            break
    # Fallback: first non-heading, non-empty line
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and not stripped.startswith("---"):
            return stripped.lstrip("- ").strip()
    return ""


def _find_linkedin_position(linkedin: LinkedInProfile, company: str) -> object | None:
    from .parser import LinkedInPosition

    for pos in linkedin.positions:
        if isinstance(pos, LinkedInPosition) and pos.company.lower() == company.lower():
            return pos
    return None
