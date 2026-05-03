"""Shared test fixtures.

Tests run against an anonymized owner slug (``tester``) so they don't depend
on whatever the upstream-author's slug happened to be.  The
``careeros_test_owner`` autouse fixture pins ``CAREEROS_OWNER_SLUG`` and
resets the cached config so each test starts from a known identity.
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import pytest

from careeros import config as careeros_config

TEST_OWNER_SLUG = "tester"
TEST_OWNER_NAME = "Test User"


@pytest.fixture(autouse=True)
def careeros_test_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the careeros owner identity for every test."""

    monkeypatch.setenv("CAREEROS_OWNER_SLUG", TEST_OWNER_SLUG)
    monkeypatch.setenv("CAREEROS_OWNER_NAME", TEST_OWNER_NAME)
    # Block any real careeros.toml at the project root from leaking in.
    monkeypatch.setenv("CAREEROS_CONFIG", "/nonexistent/careeros.toml")
    careeros_config.reset_cache()
    yield
    careeros_config.reset_cache()


@pytest.fixture()
def linkedin_csv_data() -> dict[str, str]:
    """Raw CSV strings matching LinkedIn's export format."""
    return {
        "Profile.csv": _make_csv(
            ["First Name", "Last Name", "Headline", "Summary", "Industry", "Geo Location"],
            [["Test", "User", "Senior Data Scientist", "ML leader with forecasting expertise.", "Technology", "Chicago, IL"]],
        ),
        "Positions.csv": _make_csv(
            ["Company Name", "Title", "Description", "Location", "Started On", "Finished On"],
            [
                ["Acme Corp", "Senior Data Scientist", "Led forecasting and ML services.", "Chicago, IL", "Jan 2021", "Present"],
                ["Globex", "Data Scientist", "Built pricing and demand models.", "Chicago, IL", "Jun 2018", "Dec 2020"],
            ],
        ),
        "Skills.csv": _make_csv(
            ["Name"],
            [["Python"], ["Machine Learning"], ["Forecasting"], ["SQL"]],
        ),
        "Endorsement_Received_Info.csv": _make_csv(
            ["Endorsement Date", "Skill Name", "Endorser First Name", "Endorser Last Name", "Endorsement Status"],
            [
                ["2024-01-15", "Python", "Jane", "Doe", "ACCEPTED"],
                ["2024-02-10", "Python", "Bob", "Smith", "ACCEPTED"],
                ["2024-03-01", "Forecasting", "Alice", "Lee", "ACCEPTED"],
            ],
        ),
        "Recommendations_Received.csv": _make_csv(
            ["First Name", "Last Name", "Company", "Job Title", "Text", "Creation Date", "Status"],
            [["Jane", "Doe", "Acme Corp", "VP Engineering", "An exceptional data scientist who delivers.", "2024-06-01", "VISIBLE"]],
        ),
        "Education.csv": _make_csv(
            ["School Name", "Start Date", "End Date", "Notes", "Degree Name", "Activities"],
            [["State University", "2014", "2018", "", "BS Computer Science", "Data Science Club"]],
        ),
        "Certifications.csv": _make_csv(
            ["Name", "Url", "Authority", "Started On", "Finished On", "License Number"],
            [["AWS Solutions Architect", "https://aws.amazon.com/cert", "Amazon Web Services", "2023", "", "ABC-123"]],
        ),
    }


@pytest.fixture()
def linkedin_zip(tmp_path: Path, linkedin_csv_data: dict[str, str]) -> Path:
    """Create a realistic LinkedIn export ZIP file."""
    zip_path = tmp_path / "linkedin-export.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in linkedin_csv_data.items():
            zf.writestr(name, content)
    return zip_path


@pytest.fixture()
def linkedin_zip_nested(tmp_path: Path, linkedin_csv_data: dict[str, str]) -> Path:
    """LinkedIn export ZIP with files nested in a subdirectory."""
    zip_path = tmp_path / "linkedin-nested.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in linkedin_csv_data.items():
            zf.writestr(f"Basic_LinkedInDataExport/{name}", content)
    return zip_path


@pytest.fixture()
def linkedin_zip_partial(tmp_path: Path) -> Path:
    """LinkedIn export ZIP with only Profile and Skills."""
    zip_path = tmp_path / "linkedin-partial.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(
            "Profile.csv",
            _make_csv(
                ["First Name", "Last Name", "Headline", "Summary", "Industry", "Geo Location"],
                [["Test", "User", "Engineer", "", "", ""]],
            ),
        )
        zf.writestr(
            "Skills.csv",
            _make_csv(["Name"], [["Python"]]),
        )
    return zip_path


def _make_csv(headers: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()
