"""Tests for discovered job markdown writer."""

from __future__ import annotations

from pathlib import Path

from careeros.career.finder.models import DiscoveredJob, ScoredJob
from careeros.career.finder.writer import write_discovered_jobs


def _make_scored(
    title: str = "Engineer",
    company: str = "Acme Corp",
) -> ScoredJob:
    job = DiscoveredJob(
        source="greenhouse",
        source_id="gh-acme-123",
        title=title,
        company=company,
        url="https://example.com/job/123",
        location="San Francisco, CA",
        description="Build amazing things with Python and Kubernetes.",
        salary_range="USD 150000–200000",
        tags=["engineering", "source:greenhouse"],
    )
    return ScoredJob(
        job=job,
        relevance_score=0.75,
        matched_terms=["python", "kubernetes"],
        unmatched_terms=["docker"],
    )


def test_writes_markdown_file(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]
    written = write_discovered_jobs(scored, root)
    assert len(written) == 1
    assert written[0].exists()
    assert written[0].name == "posting.md"


def test_markdown_has_frontmatter(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]
    written = write_discovered_jobs(scored, root)
    content = written[0].read_text(encoding="utf-8")
    assert content.startswith("---")
    assert "kind: job_posting" in content
    assert "company: Acme Corp" in content
    assert "status: active" in content
    assert "source: greenhouse" in content
    assert "auto-discovered" in content


def test_markdown_has_description(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]
    written = write_discovered_jobs(scored, root)
    content = written[0].read_text(encoding="utf-8")
    assert "Python and Kubernetes" in content


def test_path_convention(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored(title="Senior Engineer", company="Acme Corp")]
    written = write_discovered_jobs(scored, root)
    rel = written[0].relative_to(root)
    parts = rel.parts
    assert parts[0] == "jobs"
    assert parts[1] == "acme-corp"
    assert parts[2] == "senior-engineer"
    assert parts[3] == "posting.md"


def test_skip_mode_does_not_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]

    # First write.
    written1 = write_discovered_jobs(scored, root)
    assert len(written1) == 1

    # Second write with skip mode.
    written2 = write_discovered_jobs(scored, root, mode="skip")
    assert len(written2) == 0


def test_overwrite_mode(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]

    write_discovered_jobs(scored, root)
    written2 = write_discovered_jobs(scored, root, mode="overwrite")
    assert len(written2) == 1


def test_relevance_section_in_output(tmp_path: Path) -> None:
    root = tmp_path / "db"
    root.mkdir()
    scored = [_make_scored()]
    written = write_discovered_jobs(scored, root)
    content = written[0].read_text(encoding="utf-8")
    assert "## Relevance" in content
    assert "python" in content
    assert "kubernetes" in content
