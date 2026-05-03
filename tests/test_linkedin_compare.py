"""Tests for LinkedIn profile comparison engine."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from careeros.career.cli import app
from careeros.career.linkedin.compare import (
    ProfileComparison,
    compare_profiles,
    render_comparison_markdown,
    _normalize_company,
    _normalize_skill,
)
from careeros.career.linkedin.mapper import map_profile
from careeros.career.linkedin.parser import (
    LinkedInEducation,
    LinkedInPosition,
    LinkedInProfile,
    LinkedInSkill,
    parse_linkedin_export,
)
from careeros.career.parser import scan_documents
from careeros.career.store import CareerStore

runner = CliRunner()


def _setup_store_with_linkedin_data(
    tmp_path: Path, profile: LinkedInProfile
) -> tuple[CareerStore, Path]:
    """Import LinkedIn data and return a store with indexed docs."""
    root = tmp_path / "db"
    map_profile(profile, root)
    docs = scan_documents(root)
    db_path = tmp_path / "test.db"
    store = CareerStore(db_path)
    store.ingest_documents(docs)
    return store, root


def test_compare_finds_matching_positions(tmp_path: Path) -> None:
    profile = LinkedInProfile(
        first_name="Rick",
        last_name="Arko",
        headline="Data Scientist",
        positions=[
            LinkedInPosition(company="Acme Corp", title="Senior Data Scientist"),
            LinkedInPosition(company="Globex", title="Data Scientist"),
        ],
        skills=[LinkedInSkill(name="Python")],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, profile)
    comp = compare_profiles(store, profile)
    store.close()

    pos_statuses = {(p.company, p.status) for p in comp.position_diffs}
    assert ("Acme Corp", "match") in pos_statuses
    assert ("Globex", "match") in pos_statuses


def test_compare_detects_linkedin_only_position(tmp_path: Path) -> None:
    # Import only one position
    imported = LinkedInProfile(
        positions=[LinkedInPosition(company="Acme Corp", title="Senior DS")],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)

    # Compare against profile with an extra position
    full = LinkedInProfile(
        positions=[
            LinkedInPosition(company="Acme Corp", title="Senior DS"),
            LinkedInPosition(company="NewCorp", title="Staff Engineer"),
        ],
    )
    comp = compare_profiles(store, full)
    store.close()

    statuses = {p.company: p.status for p in comp.position_diffs}
    assert statuses["Acme Corp"] == "match"
    assert statuses["NewCorp"] == "linkedin_only"


def test_compare_detects_local_only_position(tmp_path: Path) -> None:
    # Import two positions locally
    imported = LinkedInProfile(
        positions=[
            LinkedInPosition(company="Acme Corp", title="Senior DS"),
            LinkedInPosition(company="Globex", title="Analyst"),
        ],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)

    # Compare against LinkedIn with only one
    partial = LinkedInProfile(
        positions=[LinkedInPosition(company="Acme Corp", title="Senior DS")],
    )
    comp = compare_profiles(store, partial)
    store.close()

    statuses = {p.company: p.status for p in comp.position_diffs}
    assert statuses["Acme Corp"] == "match"
    assert statuses["Globex"] == "local_only"


def test_compare_skills_match_and_diff(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        skills=[LinkedInSkill(name="Python"), LinkedInSkill(name="SQL")],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)

    # Compare with different skill set
    compare_against = LinkedInProfile(
        skills=[LinkedInSkill(name="Python"), LinkedInSkill(name="Go")],
    )
    comp = compare_profiles(store, compare_against)
    store.close()

    skill_map = {d.field: d.status for d in comp.skill_diffs}
    assert skill_map["Python"] == "match"
    assert skill_map["SQL"] == "local_only"
    assert skill_map["Go"] == "linkedin_only"


def test_compare_education(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        education=[
            LinkedInEducation(
                school_name="University of Illinois", degree_name="BS CS"
            ),
        ],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)

    comp = compare_profiles(store, imported)
    store.close()

    assert len(comp.education_diffs) == 1
    assert comp.education_diffs[0].status == "match"


def test_compare_summary_counts(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        first_name="Rick",
        headline="DS",
        positions=[LinkedInPosition(company="A", title="X")],
        skills=[LinkedInSkill(name="Python"), LinkedInSkill(name="SQL")],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)
    comp = compare_profiles(store, imported)
    store.close()

    assert comp.total_diffs > 0
    assert comp.by_status("match") >= 2  # at least position + skills


def test_render_comparison_markdown(tmp_path: Path) -> None:
    imported = LinkedInProfile(
        first_name="Rick",
        headline="DS",
        positions=[LinkedInPosition(company="Acme", title="Engineer")],
        skills=[LinkedInSkill(name="Python")],
    )
    store, root = _setup_store_with_linkedin_data(tmp_path, imported)
    comp = compare_profiles(store, imported)
    store.close()

    md = render_comparison_markdown(comp)
    assert "# LinkedIn Profile Comparison" in md
    assert "Matches:" in md
    assert "Positions" in md


def test_normalize_company_strips_suffixes() -> None:
    assert _normalize_company("Acme Corp Inc") == "acme"
    assert _normalize_company("Globex LLC") == "globex"
    assert _normalize_company("Google Corp.") == "google"
    assert _normalize_company("acme") == "acme"


def test_normalize_skill_handles_variations() -> None:
    assert _normalize_skill("Machine Learning") == "machine learning"
    assert _normalize_skill("machine-learning") == "machine learning"
    assert _normalize_skill("  Python  ") == "python"


def test_cli_compare_end_to_end(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"

    # First import data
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

    # Then compare
    result = runner.invoke(
        app,
        [
            "linkedin",
            "compare",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
        ],
    )
    assert result.exit_code == 0
    assert "Comparison Summary" in result.output


def test_cli_compare_with_write(linkedin_zip: Path, tmp_path: Path) -> None:
    db_root = tmp_path / "db"
    db_path = tmp_path / "career.db"
    report = tmp_path / "comparison.md"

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
            "compare",
            str(linkedin_zip),
            "--root",
            str(db_root),
            "--db",
            str(db_path),
            "--write",
            str(report),
        ],
    )
    assert result.exit_code == 0
    assert report.exists()
    content = report.read_text()
    assert "LinkedIn Profile Comparison" in content
