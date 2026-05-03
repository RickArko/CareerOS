"""Tests for local group markdown writer."""

from __future__ import annotations

from pathlib import Path

from careeros.career.local.models import LocalGroup
from careeros.career.local.writer import _slugify, write_group


def _make_group(**kwargs: object) -> LocalGroup:
    defaults = {
        "slug": "sdpy",
        "name": "SDPy (San Diego Python)",
        "area": "SD",
        "city": "San Diego",
        "state": "CA",
        "platform": "meetup",
        "platform_url": "https://meetup.com/pythonsd",
        "size": 3000,
        "focus": ["python", "community"],
        "relevance": ["networking"],
        "tags": ["local", "python", "source:manual"],
    }
    defaults.update(kwargs)
    return LocalGroup(**defaults)  # type: ignore[arg-type]


def test_write_group_creates_file(tmp_path: Path) -> None:
    group = _make_group()
    result = write_group(group, tmp_path)
    assert result is not None
    assert result.exists()
    assert result.name == "group.md"


def test_path_convention(tmp_path: Path) -> None:
    group = _make_group(slug="test-group", area="LA")
    result = write_group(group, tmp_path)
    assert result is not None
    expected = tmp_path / "local" / "LA" / "test-group" / "group.md"
    assert result == expected


def test_frontmatter_content(tmp_path: Path) -> None:
    group = _make_group()
    result = write_group(group, tmp_path)
    assert result is not None
    content = result.read_text(encoding="utf-8")
    assert "kind: local_group" in content
    assert "area: SD" in content
    assert "platform: meetup" in content
    assert "size: 3000" in content
    assert "status: active" in content


def test_body_has_sections(tmp_path: Path) -> None:
    group = _make_group()
    result = write_group(group, tmp_path)
    assert result is not None
    content = result.read_text(encoding="utf-8")
    assert "# SDPy (San Diego Python)" in content
    assert "## Links" in content
    assert "## Focus Areas" in content
    assert "## Notes" in content


def test_skip_mode(tmp_path: Path) -> None:
    group = _make_group()
    first = write_group(group, tmp_path, mode="skip")
    assert first is not None
    second = write_group(group, tmp_path, mode="skip")
    assert second is None


def test_overwrite_mode(tmp_path: Path) -> None:
    group = _make_group()
    first = write_group(group, tmp_path, mode="skip")
    assert first is not None
    second = write_group(group, tmp_path, mode="overwrite")
    assert second is not None


def test_slugify() -> None:
    assert _slugify("San Diego Python") == "san-diego-python"
    assert _slugify("AI/ML Group!") == "aiml-group"
    assert _slugify("  spaces  ") == "spaces"
    assert _slugify("under_score") == "under-score"
