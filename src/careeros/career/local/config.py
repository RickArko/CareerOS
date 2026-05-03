"""TOML configuration loading for local groups."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from .models import AreaConfig, LocalConfig, TravelWindow

DEFAULT_CONFIG_PATH = Path.home() / ".careeros" / "career" / "local.toml"


def _config_path() -> Path:
    override = os.environ.get("CAREEROS_LOCAL_CONFIG")
    return Path(override) if override else DEFAULT_CONFIG_PATH


def _load_toml(path: Path) -> dict[str, Any]:
    """Load TOML using tomllib (3.11+) or tomli (3.10)."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib  # type: ignore[no-redef]

    with open(path, "rb") as fh:
        return tomllib.load(fh)


def load_config(path: Path | None = None) -> LocalConfig:
    """Load local groups configuration from a TOML file.

    Returns a default ``LocalConfig`` if the file does not exist.
    """
    target = path or _config_path()
    if not target.exists():
        return LocalConfig()

    raw = _load_toml(target)
    local_section = raw.get("local", {})

    home_areas: list[str] = list(local_section.get("home_areas", []))

    areas: dict[str, AreaConfig] = {}
    for code, area_data in local_section.get("areas", {}).items():
        areas[code] = AreaConfig(
            code=code,
            label=str(area_data.get("label", code)),
            lat=float(area_data.get("lat", 0.0)),
            lon=float(area_data.get("lon", 0.0)),
            radius_mi=int(area_data.get("radius_mi", 50)),
        )

    travel: list[TravelWindow] = []
    for tw_data in local_section.get("travel", []):
        travel.append(
            TravelWindow(
                area=str(tw_data.get("area", "")),
                from_date=str(tw_data.get("from_date", "")),
                to_date=str(tw_data.get("to_date", "")),
                reason=str(tw_data.get("reason", "")),
            )
        )

    watch_groups: list[str] = list(local_section.get("watch", {}).get("groups", []))

    return LocalConfig(
        home_areas=home_areas,
        areas=areas,
        travel=travel,
        watch_groups=watch_groups,
    )
