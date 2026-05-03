"""Configuration loader for CareerOS.

A single source of truth for owner identity, workspace paths, and deployment
settings.  Resolution order (later wins):

    1. Built-in defaults
    2. ~/.config/careeros/config.toml  (or ~/.careeros/config.toml)
    3. ./careeros.toml                 (project-local)
    4. CAREEROS_* environment variables

The original codebase hardcoded a single owner (display name, slug, AWS
bucket, resume filename); everything is read from here instead.  Modules that
need any of these values should call :func:`load` and reuse the resulting
``CareerOSConfig`` instance.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - py310 fallback
    import tomli as tomllib  # type: ignore[no-redef]

PROJECT_CONFIG_FILENAME = "careeros.toml"
USER_CONFIG_FILENAME = "config.toml"
ENV_PREFIX = "CAREEROS_"

DEFAULT_OWNER_NAME = "CareerOS User"
DEFAULT_OWNER_SLUG = "me"
DEFAULT_DB_ROOT = "db"


@dataclass(frozen=True)
class OwnerConfig:
    """Identity fields used by templates, resumes, and site rendering."""

    name: str = DEFAULT_OWNER_NAME
    slug: str = DEFAULT_OWNER_SLUG
    email: str = ""
    github: str = ""
    linkedin: str = ""
    website: str = ""
    location: str = ""
    resume_filename: str = ""

    @property
    def effective_resume_filename(self) -> str:
        """Resume filename used for downloadable artifacts."""

        if self.resume_filename:
            return self.resume_filename
        slug = self.slug or DEFAULT_OWNER_SLUG
        return f"{slug}-resume.pdf"


@dataclass(frozen=True)
class WorkspaceConfig:
    """Paths to the markdown workspace and SQLite catalog."""

    db_root: Path = field(default_factory=lambda: Path(DEFAULT_DB_ROOT))
    catalog_db: Path | None = None
    config_dir: Path | None = None

    @property
    def effective_config_dir(self) -> Path:
        if self.config_dir is not None:
            return self.config_dir.expanduser()
        return Path.home() / ".careeros"

    @property
    def effective_catalog_db(self) -> Path:
        if self.catalog_db is not None:
            return self.catalog_db.expanduser()
        return self.effective_config_dir / "career" / "career.db"


@dataclass(frozen=True)
class SiteConfig:
    """Optional deployment settings used by ``careeros career site``."""

    bucket: str = ""
    domain: str = ""
    aws_profile: str = ""


@dataclass(frozen=True)
class GitHubConfig:
    """Optional settings for the GitHub integration."""

    username: str = ""


@dataclass(frozen=True)
class FinderConfig:
    """Optional config / state path overrides for the job finder."""

    config_path: Path | None = None
    state_path: Path | None = None

    def effective_config_path(self, workspace: WorkspaceConfig) -> Path:
        if self.config_path is not None:
            return self.config_path.expanduser()
        return workspace.effective_config_dir / "career" / "finder.toml"

    def effective_state_path(self, workspace: WorkspaceConfig) -> Path:
        if self.state_path is not None:
            return self.state_path.expanduser()
        return workspace.effective_config_dir / "career" / "finder_state.json"


@dataclass(frozen=True)
class LinkedInConfig:
    """Optional state path override for the LinkedIn integration."""

    state_path: Path | None = None

    def effective_state_path(self, workspace: WorkspaceConfig) -> Path:
        if self.state_path is not None:
            return self.state_path.expanduser()
        return workspace.effective_config_dir / "career" / "linkedin_state.json"


@dataclass(frozen=True)
class CareerOSConfig:
    """Resolved configuration for a CareerOS invocation."""

    owner: OwnerConfig = field(default_factory=OwnerConfig)
    workspace: WorkspaceConfig = field(default_factory=WorkspaceConfig)
    site: SiteConfig = field(default_factory=SiteConfig)
    github: GitHubConfig = field(default_factory=GitHubConfig)
    finder: FinderConfig = field(default_factory=FinderConfig)
    linkedin: LinkedInConfig = field(default_factory=LinkedInConfig)
    source_paths: tuple[Path, ...] = ()

    @property
    def owner_root(self) -> Path:
        """Path to the owner's profile workspace, e.g. ``db/jane``."""

        return self.workspace.db_root / self.owner.slug


_CACHED: CareerOSConfig | None = None


def load(*, force_reload: bool = False) -> CareerOSConfig:
    """Load and cache the active CareerOS configuration."""

    global _CACHED
    if _CACHED is not None and not force_reload:
        return _CACHED

    sources: list[Path] = []
    raw: dict[str, Any] = {}

    user_config = _user_config_path()
    if user_config and user_config.exists():
        raw = _deep_merge(raw, _read_toml(user_config))
        sources.append(user_config)

    project_config = _project_config_path()
    if project_config and project_config.exists():
        raw = _deep_merge(raw, _read_toml(project_config))
        sources.append(project_config)

    raw = _deep_merge(raw, _read_environment())

    config = _build_config(raw, source_paths=tuple(sources))
    _CACHED = config
    return config


def reset_cache() -> None:
    """Clear the cached configuration; tests or `init` should call this."""

    global _CACHED
    _CACHED = None


def _user_config_path() -> Path | None:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        candidate = Path(xdg) / "careeros" / USER_CONFIG_FILENAME
        if candidate.exists():
            return candidate
    candidate = Path.home() / ".config" / "careeros" / USER_CONFIG_FILENAME
    if candidate.exists():
        return candidate
    legacy = Path.home() / ".careeros" / USER_CONFIG_FILENAME
    if legacy.exists():
        return legacy
    return None


def _project_config_path() -> Path | None:
    override = os.environ.get(f"{ENV_PREFIX}CONFIG")
    if override:
        return Path(override).expanduser()

    cwd = Path.cwd()
    for parent in (cwd, *cwd.parents):
        candidate = parent / PROJECT_CONFIG_FILENAME
        if candidate.exists():
            return candidate
    return None


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _read_environment() -> dict[str, Any]:
    """Translate ``CAREEROS_*`` env vars into the nested config schema."""

    mapping: dict[str, tuple[str, str]] = {
        "OWNER_NAME": ("owner", "name"),
        "OWNER_SLUG": ("owner", "slug"),
        "OWNER_EMAIL": ("owner", "email"),
        "OWNER_GITHUB": ("owner", "github"),
        "OWNER_LINKEDIN": ("owner", "linkedin"),
        "OWNER_WEBSITE": ("owner", "website"),
        "OWNER_LOCATION": ("owner", "location"),
        "RESUME_FILENAME": ("owner", "resume_filename"),
        "DB_ROOT": ("workspace", "db_root"),
        "CATALOG_DB": ("workspace", "catalog_db"),
        "CONFIG_DIR": ("workspace", "config_dir"),
        "SITE_BUCKET": ("site", "bucket"),
        "SITE_DOMAIN": ("site", "domain"),
        "GITHUB_USERNAME": ("github", "username"),
        "FINDER_CONFIG": ("finder", "config_path"),
        "FINDER_STATE": ("finder", "state_path"),
        "LINKEDIN_STATE": ("linkedin", "state_path"),
    }
    out: dict[str, Any] = {}
    for env_suffix, (section, key) in mapping.items():
        value = os.environ.get(f"{ENV_PREFIX}{env_suffix}")
        if value is None or value == "":
            continue
        out.setdefault(section, {})[key] = value

    aws_profile = os.environ.get("AWS_PROFILE")
    if aws_profile:
        out.setdefault("site", {})["aws_profile"] = aws_profile

    return out


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overlay.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _build_config(
    raw: dict[str, Any], *, source_paths: tuple[Path, ...]
) -> CareerOSConfig:
    owner_raw = raw.get("owner", {}) or {}
    workspace_raw = raw.get("workspace", {}) or {}
    site_raw = raw.get("site", {}) or {}
    github_raw = raw.get("github", {}) or {}
    finder_raw = raw.get("finder", {}) or {}
    linkedin_raw = raw.get("linkedin", {}) or {}

    owner = OwnerConfig(
        name=str(owner_raw.get("name", DEFAULT_OWNER_NAME)).strip()
        or DEFAULT_OWNER_NAME,
        slug=_slugify(
            str(owner_raw.get("slug", DEFAULT_OWNER_SLUG)).strip() or DEFAULT_OWNER_SLUG
        ),
        email=str(owner_raw.get("email", "")).strip(),
        github=str(owner_raw.get("github", "")).strip(),
        linkedin=str(owner_raw.get("linkedin", "")).strip(),
        website=str(owner_raw.get("website", "")).strip(),
        location=str(owner_raw.get("location", "")).strip(),
        resume_filename=str(owner_raw.get("resume_filename", "")).strip(),
    )

    workspace = WorkspaceConfig(
        db_root=Path(str(workspace_raw.get("db_root", DEFAULT_DB_ROOT))).expanduser(),
        catalog_db=_optional_path(workspace_raw.get("catalog_db")),
        config_dir=_optional_path(workspace_raw.get("config_dir")),
    )

    site = SiteConfig(
        bucket=str(site_raw.get("bucket", "")).strip(),
        domain=str(site_raw.get("domain", "")).strip(),
        aws_profile=str(site_raw.get("aws_profile", "")).strip(),
    )

    github = GitHubConfig(
        username=str(github_raw.get("username", "")).strip(),
    )

    finder = FinderConfig(
        config_path=_optional_path(finder_raw.get("config_path")),
        state_path=_optional_path(finder_raw.get("state_path")),
    )

    linkedin = LinkedInConfig(
        state_path=_optional_path(linkedin_raw.get("state_path")),
    )

    return CareerOSConfig(
        owner=owner,
        workspace=workspace,
        site=site,
        github=github,
        finder=finder,
        linkedin=linkedin,
        source_paths=source_paths,
    )


def _optional_path(value: Any) -> Path | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return Path(str(value)).expanduser()


def _slugify(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value.strip())
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    cleaned = cleaned.strip("-")
    return cleaned or DEFAULT_OWNER_SLUG


def write_project_config(
    path: Path,
    *,
    owner: OwnerConfig,
    workspace: WorkspaceConfig | None = None,
    site: SiteConfig | None = None,
    github: GitHubConfig | None = None,
) -> Path:
    """Render a project-local ``careeros.toml`` from the supplied values."""

    workspace = workspace or WorkspaceConfig()
    site = site or SiteConfig()
    github = github or GitHubConfig()

    lines: list[str] = [
        "# CareerOS project configuration.",
        "# Generated by `careeros init`. Edit freely.",
        "",
        "[owner]",
        f'name     = "{owner.name}"',
        f'slug     = "{owner.slug}"',
        f'email    = "{owner.email}"',
        f'github   = "{owner.github}"',
        f'linkedin = "{owner.linkedin}"',
        f'website  = "{owner.website}"',
        f'location = "{owner.location}"',
    ]
    if owner.resume_filename:
        lines.append(f'resume_filename = "{owner.resume_filename}"')

    lines += [
        "",
        "[workspace]",
        f'db_root = "{workspace.db_root}"',
    ]

    lines += ["", "[site]"]
    if site.bucket:
        lines.append(f'bucket  = "{site.bucket}"')
    else:
        lines.append('# bucket  = "your-careeros-sites"')
    if site.domain:
        lines.append(f'domain  = "{site.domain}"')
    else:
        lines.append('# domain  = "careers.example.com"')

    lines += ["", "[github]"]
    if github.username:
        lines.append(f'username = "{github.username}"')
    else:
        lines.append('# username = "your-github-handle"')

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    reset_cache()
    return path


def with_overrides(config: CareerOSConfig, **kwargs: Any) -> CareerOSConfig:
    """Return a new config with the supplied top-level sections overridden."""

    return replace(config, **kwargs)


def owner_dir(root: Path, owner: OwnerConfig | None = None) -> Path:
    """Return the per-owner workspace path under ``root`` (e.g. ``db/jane``).

    This replaces the original codebase's hardcoded ``root / "rarko"``
    construction.  Modules that build owner-namespaced paths should call this
    helper rather than literal-string the slug.
    """

    if owner is None:
        owner = load().owner
    return root / owner.slug


__all__ = [
    "CareerOSConfig",
    "FinderConfig",
    "GitHubConfig",
    "LinkedInConfig",
    "OwnerConfig",
    "SiteConfig",
    "WorkspaceConfig",
    "load",
    "owner_dir",
    "reset_cache",
    "with_overrides",
    "write_project_config",
]
