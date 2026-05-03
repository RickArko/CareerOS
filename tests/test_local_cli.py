"""Tests for local groups CLI commands."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from careeros.career.local.cli import app

runner = CliRunner()


def _seed_group(root: Path, area: str, slug: str, name: str) -> Path:
    """Create a minimal group.md for testing."""
    group_dir = root / "local" / area / slug
    group_dir.mkdir(parents=True, exist_ok=True)
    group_file = group_dir / "group.md"
    group_file.write_text(
        f"""\
---
title: "{name}"
kind: local_group
name: "{name}"
area: {area}
city: Test City
state: CA
platform: meetup
platform_url: https://meetup.com/{slug}
size: 100
cadence: monthly
status: active
last_checked: 2026-03-22
tags:
  - local
  - source:manual
---
# {name}

## Notes
""",
        encoding="utf-8",
    )
    return group_file


def test_list_empty(tmp_path: Path) -> None:
    result = runner.invoke(app, ["list", "--root", str(tmp_path)])
    assert result.exit_code == 0
    assert "No local groups found" in result.output


def test_list_with_groups(tmp_path: Path) -> None:
    _seed_group(tmp_path, "SD", "sdpy", "SDPy")
    _seed_group(tmp_path, "LA", "la-ml", "LA ML")
    result = runner.invoke(app, ["list", "--root", str(tmp_path)])
    assert result.exit_code == 0
    assert "SDPy" in result.output
    assert "LA ML" in result.output


def test_list_filter_area(tmp_path: Path) -> None:
    _seed_group(tmp_path, "SD", "sdpy", "SDPy")
    _seed_group(tmp_path, "LA", "la-ml", "LA ML")
    result = runner.invoke(app, ["list", "--root", str(tmp_path), "--area", "SD"])
    assert result.exit_code == 0
    assert "SDPy" in result.output
    assert "LA ML" not in result.output


def test_check_reports(tmp_path: Path) -> None:
    _seed_group(tmp_path, "SD", "sdpy", "SDPy")
    _seed_group(tmp_path, "SD", "sd-ml", "SD ML")
    _seed_group(tmp_path, "CHI", "chipy", "ChiPy")
    result = runner.invoke(app, ["check", "--root", str(tmp_path)])
    assert result.exit_code == 0
    assert "Total groups" in result.output
    assert "SD" in result.output
    assert "CHI" in result.output


def test_add_shows_guide() -> None:
    result = runner.invoke(app, ["add"])
    assert result.exit_code == 0
    assert "Adding a Local Group" in result.output
