"""CLI tests for LinkedIn integration commands."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from careeros.career.cli import app

runner = CliRunner()


def test_linkedin_import_end_to_end(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

    # Scaffold first so ingest has profile docs
    init = runner.invoke(app, ["init", "--root", str(db_root)])
    assert init.exit_code == 0

    result = runner.invoke(
        app,
        [
            "linkedin",
            "import",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )
    assert result.exit_code == 0
    assert "Parsed" in result.output
    assert "Import Summary" in result.output
    assert "Ingested" in result.output


def test_linkedin_import_skip_mode(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

    # First import
    runner.invoke(
        app,
        [
            "linkedin",
            "import",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )

    # Second import in skip mode should report no new files
    result = runner.invoke(
        app,
        [
            "linkedin",
            "import",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
            "--mode",
            "skip",
        ],
    )
    assert result.exit_code == 0
    assert "No new files written" in result.output


def test_linkedin_import_no_ingest(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"

    result = runner.invoke(
        app,
        [
            "linkedin",
            "import",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--no-ingest",
        ],
    )
    assert result.exit_code == 0
    assert "Ingested" not in result.output


def test_linkedin_import_missing_file(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "linkedin",
            "import",
            str(tmp_path / "missing.zip"),
            "--root",
            str(tmp_path / "db"),
        ],
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_linkedin_request_guide() -> None:
    result = runner.invoke(app, ["linkedin", "request"])
    assert result.exit_code == 0
    assert "Download Your LinkedIn Data" in result.output
    assert "Settings & Privacy" in result.output


def test_linkedin_request_formal() -> None:
    result = runner.invoke(app, ["linkedin", "request", "--formal"])
    assert result.exit_code == 0
    assert "Data Subject Access Request" in result.output
    assert "Article 15" in result.output
