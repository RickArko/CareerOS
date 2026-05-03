"""Tests for LinkedIn data export parser."""

from __future__ import annotations

from pathlib import Path

from careeros.career.linkedin.parser import parse_linkedin_export


def test_parse_full_export(linkedin_zip: Path) -> None:
    profile = parse_linkedin_export(linkedin_zip)

    assert profile.first_name == "Test"
    assert profile.last_name == "User"
    assert profile.full_name == "Test User"
    assert profile.headline == "Senior Data Scientist"
    assert "forecasting" in profile.summary.lower()
    assert profile.industry == "Technology"
    assert profile.location == "Chicago, IL"

    assert len(profile.positions) == 2
    assert profile.positions[0].company == "Acme Corp"
    assert profile.positions[0].title == "Senior Data Scientist"
    assert profile.positions[1].company == "Globex"

    assert len(profile.skills) == 4
    skill_names = {s.name for s in profile.skills}
    assert "Python" in skill_names
    assert "Forecasting" in skill_names

    assert len(profile.endorsements) == 3
    python_endorsements = [
        e for e in profile.endorsements if e.skill_name == "Python"
    ]
    assert len(python_endorsements) == 2

    assert len(profile.recommendations) == 1
    assert profile.recommendations[0].first_name == "Jane"
    assert "exceptional" in profile.recommendations[0].text

    assert len(profile.education) == 1
    assert profile.education[0].school_name == "State University"
    assert profile.education[0].degree_name == "BS Computer Science"

    assert len(profile.certifications) == 1
    assert profile.certifications[0].name == "AWS Solutions Architect"
    assert profile.certifications[0].license_number == "ABC-123"


def test_parse_nested_zip(linkedin_zip_nested: Path) -> None:
    profile = parse_linkedin_export(linkedin_zip_nested)

    assert profile.first_name == "Test"
    assert len(profile.positions) == 2
    assert len(profile.skills) == 4


def test_parse_partial_export(linkedin_zip_partial: Path) -> None:
    profile = parse_linkedin_export(linkedin_zip_partial)

    assert profile.first_name == "Test"
    assert len(profile.skills) == 1
    assert profile.skills[0].name == "Python"

    # Missing CSVs produce empty lists, not errors
    assert profile.positions == []
    assert profile.endorsements == []
    assert profile.recommendations == []
    assert profile.education == []
    assert profile.certifications == []


def test_parse_nonexistent_file(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(FileNotFoundError):
        parse_linkedin_export(tmp_path / "missing.zip")
