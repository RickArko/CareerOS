"""Tests for local group scraper and seed command."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from careeros.career.local.scraper import (
    _clean_title,
    _extract_meetup_slug,
    scrape_group_url,
)

runner = CliRunner()

_SAMPLE_MEETUP_HTML = """\
<!DOCTYPE html>
<html>
<head>
<title>San Diego Machine Learning (San Diego, CA) | Meetup</title>
<meta property="og:description" content="We are a group of ML enthusiasts in San Diego.">
</head>
<body>
<span>4,200 members</span>
<script type="application/ld+json">
{"city": "San Diego", "state": "CA"}
</script>
</body>
</html>
"""

_SAMPLE_EVENTBRITE_HTML = """\
<!DOCTYPE html>
<html>
<head>
<title>SD AI Labs | Eventbrite</title>
<meta name="description" content="AI workshops and talks in San Diego.">
</head>
<body></body>
</html>
"""


def test_extract_meetup_slug() -> None:
    assert _extract_meetup_slug("https://meetup.com/pythonsd") == "pythonsd"
    assert _extract_meetup_slug("https://www.meetup.com/pythonsd/") == "pythonsd"
    assert (
        _extract_meetup_slug("https://meetup.com/San-Diego-Machine-Learning")
        == "San-Diego-Machine-Learning"
    )


def test_clean_title_meetup() -> None:
    assert _clean_title("SDPy | Meetup", "meetup") == "SDPy"
    assert (
        _clean_title("San Diego ML (San Diego, CA) | Meetup", "meetup")
        == "San Diego ML"
    )


def test_clean_title_eventbrite() -> None:
    assert _clean_title("SD AI Labs | Eventbrite", "eventbrite") == "SD AI Labs"


def test_scrape_meetup_group_with_mock() -> None:
    with patch(
        "careeros.career.local.scraper._fetch_html", return_value=_SAMPLE_MEETUP_HTML
    ):
        result = scrape_group_url("https://meetup.com/San-Diego-Machine-Learning")
    assert result["name"] == "San Diego Machine Learning"
    assert result["platform"] == "meetup"
    assert result["size"] == 4200
    assert result["city"] == "San Diego"
    assert result["state"] == "CA"
    assert result["slug"] == "San-Diego-Machine-Learning"


def test_scrape_eventbrite_with_mock() -> None:
    with patch(
        "careeros.career.local.scraper._fetch_html",
        return_value=_SAMPLE_EVENTBRITE_HTML,
    ):
        result = scrape_group_url(
            "https://eventbrite.com/o/sd-ai-labs-12345"
        )
    assert result["name"] == "SD AI Labs"
    assert result["platform"] == "eventbrite"
    assert result["slug"] == "sd-ai-labs-12345"


def test_scrape_unknown_platform() -> None:
    result = scrape_group_url("https://discord.gg/abc123")
    assert result["platform"] == "unknown"
    assert result["slug"] == ""


def test_scrape_http_error() -> None:
    from urllib.error import HTTPError

    def _raise(*_a: object, **_kw: object) -> str:
        raise HTTPError("url", 404, "Not Found", {}, None)  # type: ignore[arg-type]

    with patch("careeros.career.local.scraper._fetch_html", side_effect=_raise):
        result = scrape_group_url("https://meetup.com/nonexistent")
    # Should return defaults without crashing.
    assert result["slug"] == "nonexistent"
    assert result["name"] == "nonexistent"


def test_seed_dry_run(tmp_path: Path) -> None:
    from careeros.career.local.cli import app

    with patch(
        "careeros.career.local.scraper._fetch_html", return_value=_SAMPLE_MEETUP_HTML
    ):
        result = runner.invoke(
            app,
            [
                "seed",
                "https://meetup.com/San-Diego-Machine-Learning",
                "--root",
                str(tmp_path),
                "--area",
                "SD",
                "--dry-run",
            ],
        )
    assert result.exit_code == 0
    assert "San Diego Machine Learning" in result.output
    assert "Seeded" in result.output
    # Dry run should not create files.
    assert not (tmp_path / "local" / "SD").exists()


def test_seed_creates_file(tmp_path: Path) -> None:
    from careeros.career.local.cli import app

    with patch(
        "careeros.career.local.scraper._fetch_html", return_value=_SAMPLE_MEETUP_HTML
    ):
        result = runner.invoke(
            app,
            [
                "seed",
                "https://meetup.com/San-Diego-Machine-Learning",
                "--root",
                str(tmp_path),
                "--area",
                "SD",
            ],
        )
    assert result.exit_code == 0
    assert "Created" in result.output

    group_file = (
        tmp_path / "local" / "SD" / "san-diego-machine-learning" / "group.md"
    )
    assert group_file.exists()
    content = group_file.read_text()
    assert "kind: local_group" in content
    assert "platform: meetup" in content
    assert "San Diego Machine Learning" in content


def test_seed_skips_existing(tmp_path: Path) -> None:
    from careeros.career.local.cli import app

    with patch(
        "careeros.career.local.scraper._fetch_html", return_value=_SAMPLE_MEETUP_HTML
    ):
        # First run creates.
        runner.invoke(
            app,
            [
                "seed",
                "https://meetup.com/San-Diego-Machine-Learning",
                "--root",
                str(tmp_path),
                "--area",
                "SD",
            ],
        )
        # Second run skips.
        result = runner.invoke(
            app,
            [
                "seed",
                "https://meetup.com/San-Diego-Machine-Learning",
                "--root",
                str(tmp_path),
                "--area",
                "SD",
            ],
        )
    assert "skipped" in result.output.lower()
