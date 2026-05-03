"""CLI smoke tests for the career assistant commands."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from careeros.career.cli import app

runner = CliRunner()


def test_init_ingest_and_brief_flow(tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

    result = runner.invoke(app, ["init", "--root", str(db_root)])
    assert result.exit_code == 0
    assert (db_root / "tester" / "profile.md").exists()

    profile = db_root / "tester" / "accomplishments" / "forecast.md"
    profile.write_text(
        """---
title: Forecast Win
kind: accomplishment
company: Acme Corp
role: Senior Data Scientist
tags:
  - forecasting
  - python
---
# Forecast Win

Built a global forecasting model and improved operational accuracy.
""",
        encoding="utf-8",
    )
    posting = db_root / "jobs" / "Flock" / "post.md"
    posting.parent.mkdir(parents=True, exist_ok=True)
    posting.write_text(
        """---
title: Flock Data Scientist
kind: job_posting
company: Flock
role: Data Scientist
tags:
  - forecasting
  - python
  - sql
---
# Posting

Need someone strong in forecasting, python, and SQL.
""",
        encoding="utf-8",
    )

    ingest = runner.invoke(
        app,
        ["ingest", "--root", str(db_root), "--db", str(db_path)],
    )
    assert ingest.exit_code == 0
    assert "Ingested" in ingest.output

    search = runner.invoke(
        app,
        ["search", "forecasting", "--db", str(db_path)],
    )
    assert search.exit_code == 0
    assert "Forecast Win" in search.output

    brief = runner.invoke(
        app,
        [
            "brief",
            str(posting),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )
    assert brief.exit_code == 0
    assert "Top Supporting Evidence" in brief.output
    assert "Forecast Win" in brief.output


def test_prepare_creates_application_assets(tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

    result = runner.invoke(app, ["init", "--root", str(db_root)])
    assert result.exit_code == 0

    profile = db_root / "tester" / "accomplishments" / "forecast.md"
    profile.write_text(
        """---
title: Forecast Win
kind: accomplishment
company: Acme Corp
role: Senior Data Scientist
tags:
  - forecasting
  - python
---
# Forecast Win

Built a global forecasting model and improved operational accuracy.
""",
        encoding="utf-8",
    )
    posting = db_root / "jobs" / "Acme" / "ml-engineer" / "posting.md"
    posting.parent.mkdir(parents=True, exist_ok=True)
    posting.write_text(
        """---
title: Acme Machine Learning Engineer
kind: job_posting
company: Acme
role: Machine Learning Engineer
status: active
url: https://jobs.example.com/acme/ml-engineer
tags:
  - forecasting
  - python
  - sql
---
# Posting

Need someone strong in forecasting, python, and SQL.
""",
        encoding="utf-8",
    )

    ingest = runner.invoke(
        app,
        ["ingest", "--root", str(db_root), "--db", str(db_path)],
    )
    assert ingest.exit_code == 0

    prepare = runner.invoke(
        app,
        [
            "prepare",
            str(posting),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )
    assert prepare.exit_code == 0
    assert "Prepared:" in prepare.output
    assert "review" in prepare.output

    application = posting.parent / "application.md"
    resume = posting.parent / "resume.md"
    cover_letter = posting.parent / "cover_letter.md"
    notes = posting.parent / "notes.md"
    brief = posting.parent / "brief.md"

    assert application.exists()
    assert resume.exists()
    assert cover_letter.exists()
    assert notes.exists()
    assert brief.exists()

    assert (
        "Source URL: https://jobs.example.com/acme/ml-engineer"
        in application.read_text(encoding="utf-8")
    )
    assert "Forecast Win" in resume.read_text(encoding="utf-8")
    assert "manual" in notes.read_text(encoding="utf-8").lower()
