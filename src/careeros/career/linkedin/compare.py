"""Bidirectional comparison between CareerOS documents and LinkedIn profile."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..store import CareerStore
    from .parser import LinkedInProfile


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FieldDiff:
    """One row in the comparison report."""

    section: str
    field: str
    local_value: str
    linkedin_value: str
    status: str  # match | local_only | linkedin_only | mismatch


@dataclass(frozen=True)
class PositionDiff:
    """Comparison result for a single position / experience entry."""

    company: str
    role: str
    status: str  # match | local_only | linkedin_only
    local_title: str = ""
    linkedin_title: str = ""
    details: list[FieldDiff] = field(default_factory=list)


@dataclass(frozen=True)
class ProfileComparison:
    """Full comparison between CareerOS and LinkedIn profile."""

    profile_diffs: list[FieldDiff] = field(default_factory=list)
    position_diffs: list[PositionDiff] = field(default_factory=list)
    skill_diffs: list[FieldDiff] = field(default_factory=list)
    education_diffs: list[FieldDiff] = field(default_factory=list)

    @property
    def total_diffs(self) -> int:
        return (
            len(self.profile_diffs)
            + len(self.position_diffs)
            + len(self.skill_diffs)
            + len(self.education_diffs)
        )

    def by_status(self, status: str) -> int:
        count = 0
        count += sum(1 for d in self.profile_diffs if d.status == status)
        count += sum(1 for d in self.position_diffs if d.status == status)
        count += sum(1 for d in self.skill_diffs if d.status == status)
        count += sum(1 for d in self.education_diffs if d.status == status)
        return count


# ---------------------------------------------------------------------------
# Main comparison
# ---------------------------------------------------------------------------


def compare_profiles(
    store: CareerStore,
    linkedin: LinkedInProfile,
) -> ProfileComparison:
    """Compare local CareerOS documents against a parsed LinkedIn profile."""
    return ProfileComparison(
        profile_diffs=_compare_profile_fields(store, linkedin),
        position_diffs=_compare_positions(store, linkedin),
        skill_diffs=_compare_skills(store, linkedin),
        education_diffs=_compare_education(store, linkedin),
    )


# ---------------------------------------------------------------------------
# Profile field comparison
# ---------------------------------------------------------------------------


def _compare_profile_fields(
    store: CareerStore, linkedin: LinkedInProfile
) -> list[FieldDiff]:
    diffs: list[FieldDiff] = []
    local_profiles = store.list_documents(kind="profile", limit=50)

    # Find local headline / summary from profile docs
    local_headline = ""
    local_summary = ""
    for doc in local_profiles:
        body = str(doc.get("body", ""))
        title = str(doc.get("title", ""))
        if not local_headline and title:
            local_headline = title
        if not local_summary and body:
            # Take first paragraph as summary proxy
            paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
            if paragraphs:
                local_summary = paragraphs[0][:200]

    # Headline
    diffs.append(
        FieldDiff(
            section="Profile",
            field="Headline",
            local_value=local_headline,
            linkedin_value=linkedin.headline,
            status=_text_status(local_headline, linkedin.headline),
        )
    )

    # Summary
    diffs.append(
        FieldDiff(
            section="Profile",
            field="Summary",
            local_value=local_summary[:100]
            + ("..." if len(local_summary) > 100 else ""),
            linkedin_value=(
                linkedin.summary[:100] + ("..." if len(linkedin.summary) > 100 else "")
            ),
            status=_text_status(local_summary, linkedin.summary),
        )
    )

    # Industry
    diffs.append(
        FieldDiff(
            section="Profile",
            field="Industry",
            local_value="",
            linkedin_value=linkedin.industry,
            status="linkedin_only" if linkedin.industry else "match",
        )
    )

    # Location
    diffs.append(
        FieldDiff(
            section="Profile",
            field="Location",
            local_value="",
            linkedin_value=linkedin.location,
            status="linkedin_only" if linkedin.location else "match",
        )
    )

    return diffs


# ---------------------------------------------------------------------------
# Position comparison
# ---------------------------------------------------------------------------

_COMPANY_STRIP = re.compile(
    r"\b(inc|llc|ltd|corp|corporation|co|company|group|plc|gmbh|sa|sas)\b\.?",
    re.IGNORECASE,
)


def _normalize_company(name: str) -> str:
    n = _COMPANY_STRIP.sub("", name.lower()).strip()
    return re.sub(r"\s+", " ", n).strip(" ,.")


def _normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().strip())


def _compare_positions(
    store: CareerStore, linkedin: LinkedInProfile
) -> list[PositionDiff]:
    local_docs = store.list_documents(kind="experience", limit=100)

    # Build lookup: normalized (company, title) → doc
    local_map: dict[tuple[str, str], dict[str, object]] = {}
    for doc in local_docs:
        key = (
            _normalize_company(str(doc.get("company", ""))),
            _normalize_title(str(doc.get("role", "") or doc.get("title", ""))),
        )
        local_map[key] = doc

    matched_local_keys: set[tuple[str, str]] = set()
    diffs: list[PositionDiff] = []

    for pos in linkedin.positions:
        li_key = (_normalize_company(pos.company), _normalize_title(pos.title))

        # Try exact match first, then fuzzy on company alone
        matched_doc = local_map.get(li_key)
        matched_key = li_key

        if matched_doc is None:
            # Fuzzy: match on company name only
            for lk, ld in local_map.items():
                if lk[0] == li_key[0] and lk not in matched_local_keys:
                    matched_doc = ld
                    matched_key = lk
                    break

        if matched_doc is not None:
            matched_local_keys.add(matched_key)
            details = _position_field_diffs(matched_doc, pos)
            diffs.append(
                PositionDiff(
                    company=pos.company,
                    role=pos.title,
                    status="match",
                    local_title=str(
                        matched_doc.get("role", "") or matched_doc.get("title", "")
                    ),
                    linkedin_title=pos.title,
                    details=details,
                )
            )
        else:
            diffs.append(
                PositionDiff(
                    company=pos.company,
                    role=pos.title,
                    status="linkedin_only",
                    linkedin_title=pos.title,
                )
            )

    # Local-only positions
    for key, doc in local_map.items():
        if key not in matched_local_keys:
            diffs.append(
                PositionDiff(
                    company=str(doc.get("company", "")),
                    role=str(doc.get("role", "") or doc.get("title", "")),
                    status="local_only",
                    local_title=str(doc.get("title", "")),
                )
            )

    return diffs


def _position_field_diffs(local: dict[str, object], li_pos: object) -> list[FieldDiff]:
    from .parser import LinkedInPosition

    if not isinstance(li_pos, LinkedInPosition):
        return []

    diffs: list[FieldDiff] = []
    local_role = str(local.get("role", "") or local.get("title", ""))
    if _normalize_title(local_role) != _normalize_title(li_pos.title):
        diffs.append(
            FieldDiff(
                section="Position",
                field="Title",
                local_value=local_role,
                linkedin_value=li_pos.title,
                status="mismatch",
            )
        )
    return diffs


# ---------------------------------------------------------------------------
# Skill comparison
# ---------------------------------------------------------------------------


def _normalize_skill(name: str) -> str:
    return re.sub(r"[\s_-]+", " ", name.lower().strip())


def _compare_skills(store: CareerStore, linkedin: LinkedInProfile) -> list[FieldDiff]:
    local_docs = store.list_documents(kind="skill", limit=200)
    local_skills = {
        _normalize_skill(str(doc.get("title", ""))): str(doc.get("title", ""))
        for doc in local_docs
    }
    linkedin_skills = {_normalize_skill(s.name): s.name for s in linkedin.skills}

    diffs: list[FieldDiff] = []
    all_keys = set(local_skills.keys()) | set(linkedin_skills.keys())

    for key in sorted(all_keys):
        local_name = local_skills.get(key, "")
        li_name = linkedin_skills.get(key, "")

        if local_name and li_name:
            status = "match"
        elif local_name:
            status = "local_only"
        else:
            status = "linkedin_only"

        diffs.append(
            FieldDiff(
                section="Skills",
                field=local_name or li_name,
                local_value=local_name,
                linkedin_value=li_name,
                status=status,
            )
        )

    return diffs


# ---------------------------------------------------------------------------
# Education comparison
# ---------------------------------------------------------------------------


def _normalize_school(name: str) -> str:
    return re.sub(r"\s+", " ", name.lower().strip())


def _compare_education(
    store: CareerStore, linkedin: LinkedInProfile
) -> list[FieldDiff]:
    local_docs = store.list_documents(kind="education", limit=50)
    local_schools = {
        _normalize_school(str(doc.get("title", ""))): str(doc.get("title", ""))
        for doc in local_docs
    }
    linkedin_schools = {_normalize_school(e.school_name): e for e in linkedin.education}

    diffs: list[FieldDiff] = []
    all_keys = set(local_schools.keys()) | set(linkedin_schools.keys())

    for key in sorted(all_keys):
        local_name = local_schools.get(key, "")
        li_edu = linkedin_schools.get(key)
        li_name = li_edu.school_name if li_edu else ""

        if local_name and li_name:
            status = "match"
        elif local_name:
            status = "local_only"
        else:
            status = "linkedin_only"

        diffs.append(
            FieldDiff(
                section="Education",
                field=local_name or li_name,
                local_value=local_name,
                linkedin_value=li_name,
                status=status,
            )
        )

    return diffs


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_comparison_markdown(comp: ProfileComparison) -> str:
    """Render a ProfileComparison as a markdown report."""
    lines = [
        "# LinkedIn Profile Comparison",
        "",
        f"- Matches: {comp.by_status('match')}",
        f"- Local only: {comp.by_status('local_only')}",
        f"- LinkedIn only: {comp.by_status('linkedin_only')}",
        f"- Mismatches: {comp.by_status('mismatch')}",
        "",
    ]

    if comp.profile_diffs:
        lines += ["## Profile", ""]
        for d in comp.profile_diffs:
            lines.append(
                f"- **{d.field}** [{d.status}]: "
                f"local=`{d.local_value or '—'}` | "
                f"linkedin=`{d.linkedin_value or '—'}`"
            )
        lines.append("")

    if comp.position_diffs:
        lines += ["## Positions", ""]
        for p in comp.position_diffs:
            lines.append(f"- **{p.company} — {p.role}** [{p.status}]")
            for d in p.details:
                lines.append(
                    f"  - {d.field}: local=`{d.local_value}` | "
                    f"linkedin=`{d.linkedin_value}`"
                )
        lines.append("")

    if comp.skill_diffs:
        lines += ["## Skills", ""]
        for d in comp.skill_diffs:
            lines.append(f"- **{d.field}** [{d.status}]")
        lines.append("")

    if comp.education_diffs:
        lines += ["## Education", ""]
        for d in comp.education_diffs:
            lines.append(f"- **{d.field}** [{d.status}]")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _text_status(local: str, linkedin: str) -> str:
    if not local and not linkedin:
        return "match"
    if not local:
        return "linkedin_only"
    if not linkedin:
        return "local_only"
    if local.strip().lower() == linkedin.strip().lower():
        return "match"
    return "mismatch"
