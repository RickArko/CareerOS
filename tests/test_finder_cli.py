"""Tests for the finder CLI commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from careeros.career.cli import app

runner = CliRunner()


def test_find_help() -> None:
    result = runner.invoke(app, ["find", "--help"])
    assert result.exit_code == 0
    assert "Discover" in result.output or "find" in result.output


def test_find_sources() -> None:
    result = runner.invoke(app, ["find", "sources"])
    assert result.exit_code == 0
    assert "greenhouse" in result.output.lower()
    assert "lever" in result.output.lower()
    assert "ashby" in result.output.lower()


def test_find_configure() -> None:
    result = runner.invoke(app, ["find", "configure"])
    assert result.exit_code == 0
    assert "finder.toml" in result.output


def test_find_history_empty() -> None:
    with patch("careeros.career.finder.cli.load_state", return_value={}):
        result = runner.invoke(app, ["find", "history"])
    assert result.exit_code == 0
    assert "No search history" in result.output


def test_find_profile_empty_db(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    root = tmp_path / "db"
    root.mkdir()
    result = runner.invoke(
        app, ["find", "profile", "--root", str(root), "--db", str(db_path)]
    )
    assert result.exit_code == 0
    assert "No keywords" in result.output or "Search Profile" in result.output


def test_find_search_no_sources(tmp_path: Path) -> None:
    """Search with no configured sources should exit with error."""
    db_path = tmp_path / "test.db"
    root = tmp_path / "db"
    root.mkdir()
    with patch("careeros.career.finder.cli.load_config") as mock_config:
        from careeros.career.finder.models import FinderConfig

        mock_config.return_value = FinderConfig()
        result = runner.invoke(
            app,
            ["find", "search", "--root", str(root), "--db", str(db_path)],
        )
    assert result.exit_code == 1
    assert "No sources" in result.output


def test_find_import_url_from_file(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    root = tmp_path / "db"
    root.mkdir()
    url_file = tmp_path / "linkedin-post.yml"
    url_file.write_text(
        """
        URLS:
          https://www.linkedin.com/jobs/view/4365388094/?trackingId=abc
          https://www.linkedin.com/jobs/collections/similar-jobs/?currentJobId=4365388094
        """,
        encoding="utf-8",
    )

    sample_html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "JobPosting",
          "title": "Senior Data Scientist",
          "description": "<p>Build forecasting systems with Python.</p>",
          "datePosted": "2026-04-18T12:00:00Z",
          "hiringOrganization": {"@type": "Organization", "name": "Acme Corp"},
          "identifier": {"@type": "PropertyValue", "value": "ACME-123"},
          "jobLocation": {
            "@type": "Place",
            "address": {
              "@type": "PostalAddress",
              "addressLocality": "Chicago",
              "addressRegion": "IL"
            }
          }
        }
        </script>
      </head>
    </html>
    """

    with patch(
        "careeros.career.finder.url_import.fetch_job_page", return_value=sample_html
    ):
        result = runner.invoke(
            app,
            [
                "find",
                "import-url",
                "--from-file",
                str(url_file),
                "--root",
                str(root),
                "--db",
                str(db_path),
                "--no-ingest",
            ],
        )

    assert result.exit_code == 0
    assert "Saved 1 job" in result.output
    posting = root / "jobs" / "acme-corp" / "senior-data-scientist" / "posting.md"
    assert posting.exists()
    content = posting.read_text(encoding="utf-8")
    assert "company: Acme Corp" in content
    assert "source: linkedin" in content


def test_find_import_url_writes_stub_for_failed_extraction(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    root = tmp_path / "db"
    root.mkdir()
    url_file = tmp_path / "linkedin-posts-raw.yml"
    url_file.write_text(
        """
        URLS:
          # expired but keep around
          # https://www.linkedin.com/jobs/view/1111111111/?trackingId=old
          https://www.linkedin.com/jobs/view/4402638560/?trackingId=abc
        """,
        encoding="utf-8",
    )

    sample_html = """
    <html>
      <head>
        <link rel="canonical" href="https://www.linkedin.com/jobs/view/4402638560/?trackingId=abc" />
      </head>
    </html>
    """

    with patch(
        "careeros.career.finder.url_import.fetch_job_page", return_value=sample_html
    ):
        result = runner.invoke(
            app,
            [
                "find",
                "import-url",
                "--from-file",
                str(url_file),
                "--root",
                str(root),
                "--db",
                str(db_path),
                "--no-ingest",
            ],
        )

    assert result.exit_code == 0
    assert "Saved 1 job" in result.output
    posting = (
        root / "jobs" / "linkedin" / "imported-job-4402638560-4402638560" / "posting.md"
    )
    assert posting.exists()
    content = posting.read_text(encoding="utf-8")
    assert "company: LinkedIn" in content
    assert "stub-import" in content
    assert "Review URL: https://www.linkedin.com/jobs/view/4402638560/" in content
