"""Tests for LinkedIn recommendation engine."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from careeros.career.cli import app
from careeros.career.linkedin.compare import compare_profiles
from careeros.career.linkedin.mapper import map_profile
from careeros.career.linkedin.parser import (
    LinkedInPosition,
    LinkedInProfile,
    LinkedInSkill,
    parse_linkedin_export,
)
from careeros.career.linkedin.recommend import (
    generate_recommendations,
    render_recommendations_markdown,
)
from careeros.career.parser import scan_documents
from careeros.career.store import CareerStore
from careeros.career.templates import ensure_scaffold

runner = CliRunner()


def _setup(
    tmp_path: Path,
    linkedin: LinkedInProfile,
    *,
    scaffold: bool = False,
) -> tuple[CareerStore, ProfileComparison, Path]:
    """Import LinkedIn data, optionally scaffold, then compare."""
    root = tmp_path / "db"
    if scaffold:
        ensure_scaffold(root)
    map_profile(linkedin, root)
    docs = scan_documents(root)
    db = tmp_path / "test.db"
    store = CareerStore(db)
    store.ingest_documents(docs)
    comp = compare_profiles(store, linkedin)
    return store, comp, root


def test_recommends_missing_skills(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        skills=[LinkedInSkill(name="Python"), LinkedInSkill(name="SQL")],
    )
    # Compare against a profile missing SQL
    compare_against = LinkedInProfile(
        skills=[LinkedInSkill(name="Python")],
    )
    root = tmp_path / "db"
    map_profile(imported, root)
    docs = scan_documents(root)
    store = CareerStore(tmp_path / "test.db")
    store.ingest_documents(docs)
    comp = compare_profiles(store, compare_against)

    report = generate_recommendations(store, comp, compare_against, root)
    store.close()

    skill_recs = report.by_section("Skills")
    assert any("SQL" in r.suggestion for r in skill_recs)


def test_recommends_missing_position(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        positions=[
            LinkedInPosition(company="Acme Corp", title="Senior DS"),
            LinkedInPosition(company="Globex", title="Analyst"),
        ],
    )
    compare_against = LinkedInProfile(
        positions=[LinkedInPosition(company="Acme Corp", title="Senior DS")],
    )
    root = tmp_path / "db"
    map_profile(imported, root)
    docs = scan_documents(root)
    store = CareerStore(tmp_path / "test.db")
    store.ingest_documents(docs)
    comp = compare_profiles(store, compare_against)

    report = generate_recommendations(store, comp, compare_against, root)
    store.close()

    exp_recs = report.by_section("Experience")
    assert any("Globex" in r.suggestion for r in exp_recs)
    assert any(r.priority == "high" for r in exp_recs)


def test_recommends_headline_when_empty(tmp_path: Path) -> None:
    profile = LinkedInProfile(headline="")
    store, comp, root = _setup(tmp_path, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    headline_recs = report.by_section("Headline")
    assert any(r.action == "add" and r.priority == "high" for r in headline_recs)


def test_recommends_about_when_empty(tmp_path: Path) -> None:
    profile = LinkedInProfile(summary="")
    store, comp, root = _setup(tmp_path, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    about_recs = report.by_section("About")
    assert any(r.action == "add" and r.priority == "high" for r in about_recs)


def test_priority_ordering(tmp_path: Path) -> None:
    profile = LinkedInProfile(
        headline="",
        summary="",
        positions=[LinkedInPosition(company="Acme Corp", title="DS")],
        skills=[LinkedInSkill(name="Python")],
    )
    store, comp, root = _setup(tmp_path, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    if len(report.recommendations) >= 2:
        priorities = [r.priority for r in report.recommendations]
        order = {"high": 0, "medium": 1, "low": 2}
        ranks = [order.get(p, 3) for p in priorities]
        assert ranks == sorted(ranks)


def test_render_recommendations_markdown(tmp_path: Path) -> None:
    profile = LinkedInProfile(
        headline="",
        positions=[LinkedInPosition(company="Acme", title="Eng")],
        skills=[LinkedInSkill(name="Python")],
    )
    store, comp, root = _setup(tmp_path, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    md = render_recommendations_markdown(report)
    assert "# LinkedIn Profile Recommendations" in md
    assert "high" in md or "medium" in md or "low" in md


def test_report_by_priority(tmp_path: Path) -> None:
    profile = LinkedInProfile(headline="", summary="")
    store, comp, root = _setup(tmp_path, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    high = report.by_priority("high")
    assert all(r.priority == "high" for r in high)


def test_cli_recommend_end_to_end(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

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

    result = runner.invoke(
        app,
        [
            "linkedin",
            "recommend",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )
    assert result.exit_code == 0


def test_cli_recommend_with_priority_filter(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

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

    result = runner.invoke(
        app,
        [
            "linkedin",
            "recommend",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
            "--priority",
            "high",
        ],
    )
    assert result.exit_code == 0


def test_cli_recommend_with_write(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"
    report_path = tmp_path / "recs.md"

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

    result = runner.invoke(
        app,
        [
            "linkedin",
            "recommend",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
            "--write",
            str(report_path),
        ],
    )
    assert result.exit_code == 0
    if report_path.exists():
        content = report_path.read_text()
        assert "Recommendations" in content
