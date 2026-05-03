"""TOML configuration loading for the GitHub integration."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path.home() / ".careeros" / "career" / "github.toml"


@dataclass(frozen=True)
class GithubConfig:
    """Configuration for GitHub data import and enrichment."""

    username: str = ""
    token_env: str = "GITHUB_TOKEN"
    export_path: str = ""
    repos_dirs: list[str] = field(default_factory=lambda: ["~/Git"])
    include_forks: bool = False
    include_private: bool = True
    max_commits_per_repo: int = 500


def _config_path() -> Path:
    override = os.environ.get("CAREEROS_GITHUB_CONFIG")
    return Path(override) if override else DEFAULT_CONFIG_PATH


def _load_toml(path: Path) -> dict[str, Any]:
    """Load TOML using tomllib (3.11+) or tomli (3.10)."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib  # type: ignore[no-redef]

    with open(path, "rb") as fh:
        return tomllib.load(fh)


def load_config(path: Path | None = None) -> GithubConfig:
    """Load GitHub configuration from a TOML file.

    Returns a default ``GithubConfig`` if the file does not exist.
    """
    target = path or _config_path()
    if not target.exists():
        return GithubConfig()

    raw = _load_toml(target)
    section = raw.get("github", {})

    repos_dirs_raw = section.get("repos_dirs", ["~/Git"])
    if isinstance(repos_dirs_raw, str):
        repos_dirs_raw = [repos_dirs_raw]

    return GithubConfig(
        username=str(section.get("username", "")),
        token_env=str(section.get("token_env", "GITHUB_TOKEN")),
        export_path=str(section.get("export_path", "")),
        repos_dirs=[str(d) for d in repos_dirs_raw],
        include_forks=bool(section.get("include_forks", False)),
        include_private=bool(section.get("include_private", True)),
        max_commits_per_repo=int(section.get("max_commits_per_repo", 500)),
    )
