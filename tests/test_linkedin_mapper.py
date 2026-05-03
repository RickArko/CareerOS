"""Tests for LinkedIn → CareerOS markdown mapper."""

from __future__ import annotations

from pathlib import Path

from careeros.career.linkedin.mapper import map_profile, _slugify
from careeros.career.linkedin.parser import (
    LinkedInCertification,
    LinkedInEducation,
    LinkedInEndorsement,
    LinkedInPosition,
    LinkedInProfile,
    LinkedInRecommendation,
    LinkedInSkill,
    parse_linkedin_export,
)
from careeros.career.parser import parse_document


def _basic_profile() -> LinkedInProfile:
    return LinkedInProfile(
        first_name="Rick",
        last_name="Arko",
        headline="Senior Data Scientist",
        summary="ML leader.",
        industry="Technology",
        location="Chicago, IL",
        positions=[
            LinkedInPosition(
                company="Acme Corp",
                title="Senior Data Scientist",
                description="Led forecasting.",
                started_on="Jan 2021",
                finished_on="",
            ),
        ],
        skills=[
            LinkedInSkill(name="Python"),
            LinkedInSkill(name="Machine Learning"),
        ],
        endorsements=[
            LinkedInEndorsement(skill_name="Python", endorser_first_name="Jane"),
            LinkedInEndorsement(skill_name="Python", endorser_first_name="Bob"),
        ],
        recommendations=[
            LinkedInRecommendation(
                first_name="Jane",
                last_name="Doe",
                company="Acme Corp",
                text="Rick is excellent.",
            ),
        ],
        education=[
            LinkedInEducation(
                school_name="University of Illinois",
                degree_name="BS Computer Science",
                start_date="2014",
                end_date="2018",
            ),
        ],
        certifications=[
            LinkedInCertification(
                name="AWS Solutions Architect",
                authority="Amazon Web Services",
            ),
        ],
    )


def test_map_creates_expected_files(tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = _basic_profile()

    written = map_profile(profile, root)

    assert len(written) >= 6
    assert (root / "tester" / "linkedin-profile.md").exists()
    assert (root / "tester" / "experience" / "acme-corp-senior-data-scientist.md").exists()
    assert (root / "tester" / "skills" / "python.md").exists()
    assert (root / "tester" / "skills" / "machine-learning.md").exists()
    assert (root / "tester" / "stories" / "linkedin-rec-1.md").exists()
    assert (root / "tester" / "education" / "university-of-illinois.md").exists()
    assert (root / "tester" / "skills" / "cert-aws-solutions-architect.md").exists()


def test_map_skip_mode_preserves_existing(tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = _basic_profile()

    # First import
    map_profile(profile, root, mode="skip")

    # Write custom content to an existing file
    exp_path = root / "tester" / "experience" / "acme-corp-senior-data-scientist.md"
    exp_path.write_text("custom content", encoding="utf-8")

    # Second import in skip mode should not overwrite
    map_profile(profile, root, mode="skip")
    assert exp_path.read_text() == "custom content"


def test_map_overwrite_mode_replaces_existing(tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = _basic_profile()

    map_profile(profile, root, mode="skip")

    exp_path = root / "tester" / "experience" / "acme-corp-senior-data-scientist.md"
    exp_path.write_text("custom content", encoding="utf-8")

    map_profile(profile, root, mode="overwrite")
    content = exp_path.read_text()
    assert content != "custom content"
    assert "Acme Corp" in content


def test_generated_files_parse_via_career_parser(tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = _basic_profile()

    map_profile(profile, root)

    exp_path = root / "tester" / "experience" / "acme-corp-senior-data-scientist.md"
    doc = parse_document(exp_path, root)

    assert doc.kind == "experience"
    assert doc.company == "Acme Corp"
    assert doc.role == "Senior Data Scientist"
    assert "linkedin" in doc.tags


def test_endorsement_count_merged_into_skills(tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = _basic_profile()

    map_profile(profile, root)

    skill_path = root / "tester" / "skills" / "python.md"
    content = skill_path.read_text()
    assert "endorsements: 2" in content


def test_map_from_zip_end_to_end(linkedin_zip: Path, tmp_path: Path) -> None:
    root = tmp_path / "db"
    profile = parse_linkedin_export(linkedin_zip)
    written = map_profile(profile, root)

    assert len(written) >= 8  # profile + 2 positions + 4 skills + 1 rec + 1 edu + 1 cert
    for path in written:
        assert path.exists()
        assert path.stat().st_size > 0


def test_slugify_handles_special_chars() -> None:
    assert _slugify("Machine Learning") == "machine-learning"
    assert _slugify("C++/C#") == "cc"
    assert _slugify("  Spaces  ") == "spaces"
    assert _slugify("AWS Solutions Architect") == "aws-solutions-architect"
