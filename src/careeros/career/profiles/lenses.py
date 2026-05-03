"""Profile lenses — reframing rules for each variant.

A lens defines HOW to present career data, not WHAT data to include.  The
generator reads from ``career.db`` and applies the lens to produce a profile
variant.

Lenses are loaded from the user's workspace at::

    db/<owner.slug>/profiles/lenses.toml

If that file is missing, a minimal default lens is used so the rest of the
pipeline continues to work.  See
``examples/jane-doe/db/jane/profiles/lenses.toml`` for an example with
multiple variants.

Adding a new variant = adding a new ``[[lens]]`` table in ``lenses.toml``.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from careeros.config import OwnerConfig, owner_dir
from careeros.config import load as load_careeros_config

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - py310 fallback
    import tomli as tomllib  # type: ignore[no-redef]


@dataclass(frozen=True)
class ExperienceReframe:
    """Override rules for a specific company's experience entry."""

    company_match: str  # case-insensitive substring match on company
    title_override: str = ""
    company_label: str = ""
    consolidate: bool = False  # merge multiple roles into one entry
    bullet_filter: str = ""  # "all" | "leadership" | "technical" | "outcomes"


@dataclass(frozen=True)
class ProfileLens:
    """Defines how to reframe career data for a specific audience."""

    id: str
    name: str
    color: str
    filename: str
    best_for: str

    headline: str
    summary: str

    metrics: list[tuple[str, str]] = field(default_factory=list)

    skills_emphasized: list[str] = field(default_factory=list)
    skills_other: list[str] = field(default_factory=list)

    experience_reframes: list[ExperienceReframe] = field(default_factory=list)

    bullet_sources: list[str] = field(
        default_factory=lambda: ["experience", "accomplishment"]
    )

    education_detail: str = ""

    bullet_style: str = "technical"


def default_lens(owner: OwnerConfig | None = None) -> ProfileLens:
    """Generic fallback lens used when the user hasn't authored their own."""

    if owner is None:
        owner = load_careeros_config().owner

    safe_name = (owner.name or "Profile").replace(" ", "_") or "Profile"
    return ProfileLens(
        id="default",
        name="Default",
        color="#4a9eff",
        filename=f"{safe_name}_Resume",
        best_for="Generic resume — author your own lenses to specialize.",
        headline=owner.name or "Senior Engineer",
        summary=(
            "Edit db/<owner>/profiles/lenses.toml to define one or more "
            "lenses tailored to the roles you target.  See "
            "examples/jane-doe/db/jane/profiles/lenses.toml for a model."
        ),
    )


def load_lenses(owner: OwnerConfig | None = None) -> list[ProfileLens]:
    """Load the user's profile lenses from disk.

    Returns ``[default_lens()]`` when no ``lenses.toml`` is present.
    """

    config = load_careeros_config()
    owner = owner or config.owner

    candidates = [
        owner_dir(config.workspace.db_root, owner) / "profiles" / "lenses.toml",
        config.workspace.effective_config_dir / "profiles" / "lenses.toml",
    ]
    for path in candidates:
        if path.exists():
            return _load_from_path(path)

    return [default_lens(owner)]


def _load_from_path(path: Path) -> list[ProfileLens]:
    with path.open("rb") as fh:
        data = tomllib.load(fh)

    raw_lenses = data.get("lens", [])
    if not isinstance(raw_lenses, list):
        return [default_lens()]

    return [_lens_from_raw(item) for item in raw_lenses]


def _lens_from_raw(raw: dict[str, Any]) -> ProfileLens:
    metrics = [
        (str(m.get("label", "")), str(m.get("query", "")))
        for m in raw.get("metrics", [])
        if isinstance(m, dict)
    ]
    reframes = [
        ExperienceReframe(
            company_match=str(r.get("company_match", "")),
            title_override=str(r.get("title_override", "")),
            company_label=str(r.get("company_label", "")),
            consolidate=bool(r.get("consolidate", False)),
            bullet_filter=str(r.get("bullet_filter", "")),
        )
        for r in raw.get("experience_reframes", [])
        if isinstance(r, dict)
    ]
    return ProfileLens(
        id=str(raw.get("id", "lens")),
        name=str(raw.get("name", "Lens")),
        color=str(raw.get("color", "#4a9eff")),
        filename=str(raw.get("filename", "Profile_Resume")),
        best_for=str(raw.get("best_for", "")),
        headline=str(raw.get("headline", "")),
        summary=str(raw.get("summary", "")),
        metrics=metrics,
        skills_emphasized=list(raw.get("skills_emphasized", [])),
        skills_other=list(raw.get("skills_other", [])),
        experience_reframes=reframes,
        bullet_sources=list(
            raw.get("bullet_sources", ["experience", "accomplishment"])
        ),
        education_detail=str(raw.get("education_detail", "")),
        bullet_style=str(raw.get("bullet_style", "technical")),
    )


class _LensesAccessor:
    """Lazy accessor for backwards-compatible ``LENSES`` imports.

    Existing call sites like ``from .lenses import LENSES`` and ``for lens in
    LENSES`` keep working, while the source of truth remains the user's
    ``lenses.toml`` (loaded fresh per access).
    """

    def __iter__(self) -> Any:
        return iter(load_lenses())

    def __len__(self) -> int:
        return len(load_lenses())

    def __getitem__(self, idx: int) -> ProfileLens:
        return load_lenses()[idx]


LENSES = _LensesAccessor()


__all__ = [
    "LENSES",
    "ExperienceReframe",
    "ProfileLens",
    "default_lens",
    "load_lenses",
]
