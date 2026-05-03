"""Tests for local groups TOML configuration loading."""

from __future__ import annotations

from pathlib import Path

from careeros.career.local.config import load_config


def test_load_config_missing_file(tmp_path: Path) -> None:
    config = load_config(tmp_path / "nonexistent.toml")
    assert config.home_areas == []
    assert config.areas == {}
    assert config.travel == []
    assert config.watch_groups == []


def test_load_config_minimal(tmp_path: Path) -> None:
    toml_file = tmp_path / "local.toml"
    toml_file.write_text(
        '[local]\nhome_areas = ["SD"]\n',
        encoding="utf-8",
    )
    config = load_config(toml_file)
    assert config.home_areas == ["SD"]
    assert config.areas == {}


def test_load_config_full(tmp_path: Path) -> None:
    toml_file = tmp_path / "local.toml"
    toml_file.write_text(
        """\
[local]
home_areas = ["SD", "LA"]

[local.areas.SD]
label = "San Diego"
lat = 32.7157
lon = -117.1611
radius_mi = 50

[local.areas.CHI]
label = "Chicago"
lat = 41.8781
lon = -87.6298
radius_mi = 100

[[local.travel]]
area = "CHI"
from_date = "2026-05-01"
to_date = "2026-05-10"
reason = "ChiPy trip"

[local.watch]
groups = ["chipy", "sdpy"]
""",
        encoding="utf-8",
    )
    config = load_config(toml_file)
    assert config.home_areas == ["SD", "LA"]
    assert "SD" in config.areas
    assert config.areas["SD"].lat == 32.7157
    assert config.areas["CHI"].radius_mi == 100
    assert len(config.travel) == 1
    assert config.travel[0].area == "CHI"
    assert config.travel[0].reason == "ChiPy trip"
    assert config.watch_groups == ["chipy", "sdpy"]


def test_load_config_env_override(tmp_path: Path, monkeypatch: object) -> None:
    toml_file = tmp_path / "custom.toml"
    toml_file.write_text(
        '[local]\nhome_areas = ["CHI"]\n',
        encoding="utf-8",
    )
    import os

    monkeypatch.setattr(os, "environ", {**os.environ, "CAREEROS_LOCAL_CONFIG": str(toml_file)})  # type: ignore[attr-defined]

    from careeros.career.local.config import _config_path

    assert _config_path() == toml_file
