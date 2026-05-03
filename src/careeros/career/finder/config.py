"""TOML configuration loading for the job finder."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from careeros.config import load as load_careeros_config

from .models import FinderConfig, SourceConfig


def _config_path() -> Path:
    override = os.environ.get("CAREEROS_FINDER_CONFIG")
    if override:
        return Path(override).expanduser()
    config = load_careeros_config()
    return config.finder.effective_config_path(config.workspace)


def _load_toml(path: Path) -> dict[str, Any]:
    """Load TOML using tomllib (3.11+) or tomli (3.10)."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib  # type: ignore[no-redef]

    with open(path, "rb") as fh:
        return tomllib.load(fh)


def load_config(path: Path | None = None) -> FinderConfig:
    """Load finder configuration from a TOML file.

    Returns a default ``FinderConfig`` if the file does not exist.
    """
    target = path or _config_path()
    if not target.exists():
        return FinderConfig()

    raw = _load_toml(target)
    finder_section = raw.get("finder", {})

    sources: list[SourceConfig] = []
    for name, src_data in raw.get("sources", {}).items():
        sources.append(
            SourceConfig(
                name=name,
                enabled=bool(src_data.get("enabled", True)),
                base_url=str(src_data.get("base_url", "")),
                extra={
                    k: v
                    for k, v in src_data.items()
                    if k not in ("enabled", "base_url")
                },
            )
        )

    return FinderConfig(
        sources=sources,
        min_relevance=float(finder_section.get("min_relevance", 0.3)),
        max_results_per_source=int(finder_section.get("max_results_per_source", 25)),
        location=str(finder_section.get("location", "")),
        remote_ok=bool(finder_section.get("remote_ok", True)),
        keywords_override=list(finder_section.get("keywords", [])),
    )
