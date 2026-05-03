"""Tests for career document parsing and metadata inference."""

from __future__ import annotations

from pathlib import Path

from careeros.career.parser import parse_document


def test_parse_document_reads_frontmatter_and_body(tmp_path: Path) -> None:
    root = tmp_path / "db"
    target = root / "tester" / "accomplishments" / "forecast-win.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        """---
title: Forecast Accuracy Win
kind: accomplishment
company: Acme Corp
role: Senior Data Scientist
status: active
tags:
  - forecasting
  - impact
---
# Forecast Accuracy Win

Reduced error from 30% to 15% with a global model.
""",
        encoding="utf-8",
    )

    document = parse_document(target, root)

    assert document.title == "Forecast Accuracy Win"
    assert document.kind == "accomplishment"
    assert document.company == "Acme Corp"
    assert document.role == "Senior Data Scientist"
    assert "forecasting" in document.tags
    assert "Reduced error" in document.body
    assert document.rel_path == "db/tester/accomplishments/forecast-win.md"


def test_parse_document_infers_kind_from_path_when_missing_frontmatter(
    tmp_path: Path,
) -> None:
    root = tmp_path / "db"
    target = root / "jobs" / "Flock" / "post.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "# Flock Data Scientist\n\nBuild predictive tools.", encoding="utf-8"
    )

    document = parse_document(target, root)

    assert document.title == "Flock Data Scientist"
    assert document.kind == "job_posting"
    assert document.company == "Flock"
