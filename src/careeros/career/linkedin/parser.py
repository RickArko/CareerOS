"""Parse LinkedIn data export ZIP files into typed dataclasses."""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# LinkedIn CSV column mappings
# ---------------------------------------------------------------------------

_PROFILE_COLS = {
    "first_name": "First Name",
    "last_name": "Last Name",
    "headline": "Headline",
    "summary": "Summary",
    "industry": "Industry",
    "location": "Geo Location",
}

_POSITION_COLS = {
    "company": "Company Name",
    "title": "Title",
    "description": "Description",
    "location": "Location",
    "started_on": "Started On",
    "finished_on": "Finished On",
}

_SKILL_COLS = {"name": "Name"}

_ENDORSEMENT_COLS = {
    "skill_name": "Skill Name",
    "endorser_first_name": "Endorser First Name",
    "endorser_last_name": "Endorser Last Name",
    "endorsement_date": "Endorsement Date",
    "status": "Endorsement Status",
}

_RECOMMENDATION_COLS = {
    "first_name": "First Name",
    "last_name": "Last Name",
    "company": "Company",
    "job_title": "Job Title",
    "text": "Text",
    "creation_date": "Creation Date",
    "status": "Status",
}

_EDUCATION_COLS = {
    "school_name": "School Name",
    "degree_name": "Degree Name",
    "start_date": "Start Date",
    "end_date": "End Date",
    "notes": "Notes",
    "activities": "Activities",
}

_CERTIFICATION_COLS = {
    "name": "Name",
    "authority": "Authority",
    "url": "Url",
    "started_on": "Started On",
    "finished_on": "Finished On",
    "license_number": "License Number",
}

# Filenames inside the LinkedIn export ZIP
_CSV_FILES: dict[str, str] = {
    "profile": "Profile.csv",
    "positions": "Positions.csv",
    "skills": "Skills.csv",
    "endorsements": "Endorsement_Received_Info.csv",
    "recommendations": "Recommendations_Received.csv",
    "education": "Education.csv",
    "certifications": "Certifications.csv",
}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LinkedInPosition:
    company: str
    title: str
    description: str = ""
    location: str = ""
    started_on: str = ""
    finished_on: str = ""


@dataclass(frozen=True)
class LinkedInSkill:
    name: str


@dataclass(frozen=True)
class LinkedInEndorsement:
    skill_name: str
    endorser_first_name: str = ""
    endorser_last_name: str = ""
    endorsement_date: str = ""
    status: str = ""


@dataclass(frozen=True)
class LinkedInRecommendation:
    first_name: str
    last_name: str
    company: str = ""
    job_title: str = ""
    text: str = ""
    creation_date: str = ""
    status: str = ""


@dataclass(frozen=True)
class LinkedInEducation:
    school_name: str
    degree_name: str = ""
    start_date: str = ""
    end_date: str = ""
    notes: str = ""
    activities: str = ""


@dataclass(frozen=True)
class LinkedInCertification:
    name: str
    authority: str = ""
    url: str = ""
    started_on: str = ""
    finished_on: str = ""
    license_number: str = ""


@dataclass(frozen=True)
class LinkedInProfile:
    first_name: str = ""
    last_name: str = ""
    headline: str = ""
    summary: str = ""
    industry: str = ""
    location: str = ""
    positions: list[LinkedInPosition] = field(default_factory=list)
    skills: list[LinkedInSkill] = field(default_factory=list)
    endorsements: list[LinkedInEndorsement] = field(default_factory=list)
    recommendations: list[LinkedInRecommendation] = field(default_factory=list)
    education: list[LinkedInEducation] = field(default_factory=list)
    certifications: list[LinkedInCertification] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.last_name]
        return " ".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def parse_linkedin_export(zip_path: Path) -> LinkedInProfile:
    """Parse a LinkedIn data export ZIP and return a typed profile.

    Handles partial exports gracefully — missing CSV files produce empty
    lists rather than errors.
    """
    zip_path = Path(zip_path).expanduser().resolve()
    if not zip_path.exists():
        raise FileNotFoundError(f"LinkedIn export not found: {zip_path}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        profile_data = _parse_profile_csv(zf, names)
        positions = _parse_positions(zf, names)
        skills = _parse_skills(zf, names)
        endorsements = _parse_endorsements(zf, names)
        recommendations = _parse_recommendations(zf, names)
        education = _parse_education(zf, names)
        certifications = _parse_certifications(zf, names)

    return LinkedInProfile(
        **profile_data,
        positions=positions,
        skills=skills,
        endorsements=endorsements,
        recommendations=recommendations,
        education=education,
        certifications=certifications,
    )


# ---------------------------------------------------------------------------
# Internal CSV readers
# ---------------------------------------------------------------------------


def _read_csv(zf: zipfile.ZipFile, names: set[str], key: str) -> list[dict[str, str]]:
    """Read a CSV file from the ZIP, returning rows as dicts."""
    filename = _CSV_FILES[key]
    # LinkedIn exports sometimes nest files in a subdirectory
    target = _find_csv(names, filename)
    if target is None:
        return []

    raw = zf.read(target)
    text = raw.decode("utf-8-sig")  # LinkedIn CSVs use BOM
    reader = csv.DictReader(io.StringIO(text))
    return list(reader)


def _find_csv(names: set[str], filename: str) -> str | None:
    """Find a CSV in the ZIP, handling optional subdirectory nesting."""
    if filename in names:
        return filename
    for name in names:
        if name.endswith("/" + filename) or name.endswith("\\" + filename):
            return name
    return None


def _get(row: dict[str, str], col: str) -> str:
    """Safely get a column value, stripping whitespace."""
    return row.get(col, "").strip()


def _parse_profile_csv(zf: zipfile.ZipFile, names: set[str]) -> dict[str, str]:
    rows = _read_csv(zf, names, "profile")
    if not rows:
        return {
            "first_name": "",
            "last_name": "",
            "headline": "",
            "summary": "",
            "industry": "",
            "location": "",
        }
    row = rows[0]
    return {field: _get(row, col) for field, col in _PROFILE_COLS.items()}


def _parse_positions(zf: zipfile.ZipFile, names: set[str]) -> list[LinkedInPosition]:
    return [
        LinkedInPosition(
            company=_get(row, _POSITION_COLS["company"]),
            title=_get(row, _POSITION_COLS["title"]),
            description=_get(row, _POSITION_COLS["description"]),
            location=_get(row, _POSITION_COLS["location"]),
            started_on=_get(row, _POSITION_COLS["started_on"]),
            finished_on=_get(row, _POSITION_COLS["finished_on"]),
        )
        for row in _read_csv(zf, names, "positions")
        if _get(row, _POSITION_COLS["company"])
    ]


def _parse_skills(zf: zipfile.ZipFile, names: set[str]) -> list[LinkedInSkill]:
    return [
        LinkedInSkill(name=_get(row, _SKILL_COLS["name"]))
        for row in _read_csv(zf, names, "skills")
        if _get(row, _SKILL_COLS["name"])
    ]


def _parse_endorsements(
    zf: zipfile.ZipFile, names: set[str]
) -> list[LinkedInEndorsement]:
    return [
        LinkedInEndorsement(
            skill_name=_get(row, _ENDORSEMENT_COLS["skill_name"]),
            endorser_first_name=_get(row, _ENDORSEMENT_COLS["endorser_first_name"]),
            endorser_last_name=_get(row, _ENDORSEMENT_COLS["endorser_last_name"]),
            endorsement_date=_get(row, _ENDORSEMENT_COLS["endorsement_date"]),
            status=_get(row, _ENDORSEMENT_COLS["status"]),
        )
        for row in _read_csv(zf, names, "endorsements")
        if _get(row, _ENDORSEMENT_COLS["skill_name"])
    ]


def _parse_recommendations(
    zf: zipfile.ZipFile, names: set[str]
) -> list[LinkedInRecommendation]:
    return [
        LinkedInRecommendation(
            first_name=_get(row, _RECOMMENDATION_COLS["first_name"]),
            last_name=_get(row, _RECOMMENDATION_COLS["last_name"]),
            company=_get(row, _RECOMMENDATION_COLS["company"]),
            job_title=_get(row, _RECOMMENDATION_COLS["job_title"]),
            text=_get(row, _RECOMMENDATION_COLS["text"]),
            creation_date=_get(row, _RECOMMENDATION_COLS["creation_date"]),
            status=_get(row, _RECOMMENDATION_COLS["status"]),
        )
        for row in _read_csv(zf, names, "recommendations")
        if _get(row, _RECOMMENDATION_COLS["first_name"])
    ]


def _parse_education(zf: zipfile.ZipFile, names: set[str]) -> list[LinkedInEducation]:
    return [
        LinkedInEducation(
            school_name=_get(row, _EDUCATION_COLS["school_name"]),
            degree_name=_get(row, _EDUCATION_COLS["degree_name"]),
            start_date=_get(row, _EDUCATION_COLS["start_date"]),
            end_date=_get(row, _EDUCATION_COLS["end_date"]),
            notes=_get(row, _EDUCATION_COLS["notes"]),
            activities=_get(row, _EDUCATION_COLS["activities"]),
        )
        for row in _read_csv(zf, names, "education")
        if _get(row, _EDUCATION_COLS["school_name"])
    ]


def _parse_certifications(
    zf: zipfile.ZipFile, names: set[str]
) -> list[LinkedInCertification]:
    return [
        LinkedInCertification(
            name=_get(row, _CERTIFICATION_COLS["name"]),
            authority=_get(row, _CERTIFICATION_COLS["authority"]),
            url=_get(row, _CERTIFICATION_COLS["url"]),
            started_on=_get(row, _CERTIFICATION_COLS["started_on"]),
            finished_on=_get(row, _CERTIFICATION_COLS["finished_on"]),
            license_number=_get(row, _CERTIFICATION_COLS["license_number"]),
        )
        for row in _read_csv(zf, names, "certifications")
        if _get(row, _CERTIFICATION_COLS["name"])
    ]
