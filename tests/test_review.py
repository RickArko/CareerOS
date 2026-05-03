"""Tests for the DOCX review/export workflow."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("docx")

from careeros.career.review import export_to_docx, import_from_docx


def test_docx_round_trip_handles_long_frontmatter(tmp_path: Path) -> None:
    md_path = tmp_path / "resume.md"
    long_role = (
        "Plaid hiring Senior Machine Learning Engineer - Payments in San Francisco, CA "
        "Senior Machine Learning Engineer Payments at Plaid 4365388094"
    )
    md_path.write_text(
        "\n".join(
            [
                "---",
                "title: Resume — " + long_role,
                "kind: resume",
                "company: LinkedIn",
                "role: " + long_role,
                "status: draft",
                "tags:",
                "  - resume",
                "  - draft",
                "  - source:linkedin",
                "  - stub-import",
                "  - needs-review",
                "  - auto-discovered",
                "---",
                "# Test User",
                "",
                "Tailored draft body.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    docx_path = export_to_docx(md_path)

    assert docx_path.exists()

    round_trip = tmp_path / "resume-roundtrip.md"
    imported_path = import_from_docx(docx_path, round_trip)
    content = imported_path.read_text(encoding="utf-8")

    assert imported_path == round_trip.resolve()
    assert "title: Resume — " in content
    assert "stub-import" in content
    assert "# Test User" in content
    assert "Tailored draft body." in content
