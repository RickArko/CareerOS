"""Tests for site content selection and data models."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from careeros.career.models import CareerDocument
from careeros.career.site.generator import select_site_content
from careeros.career.site.models import (
    JobSiteData,
    SiteExperience,
    SiteProject,
    SiteSkill,
)
from careeros.career.store import CareerStore


def _make_doc(
    tmp_path: Path,
    *,
    name: str,
    kind: str,
    tags: list[str] | None = None,
    body: str = "",
    company: str = "",
    role: str = "",
    metadata: dict[str, object] | None = None,
) -> CareerDocument:
    """Helper to build a CareerDocument rooted under tmp_path."""
    rel = f"db/{name}.md"
    return CareerDocument(
        path=str(tmp_path / rel),
        rel_path=rel,
        title=name,
        kind=kind,
        source_type="markdown",
        company=company,
        role=role,
        tags=tags or [],
        body=body,
        sha256="abc123",
        modified_at="2026-01-01T00:00:00+00:00",
        metadata=metadata or {},
    )


def _make_store(tmp_path: Path) -> CareerStore:
    """Create a fresh CareerStore in a temp directory."""
    return CareerStore(path=tmp_path / "career.db")


# ---- Model construction tests ----


class TestSiteModels:
    def test_site_experience_construction(self) -> None:
        exp = SiteExperience(
            company="Acme",
            role="Engineer",
            start="2023-01",
            end="2024-06",
            highlights=["Built pipelines", "Led team"],
        )
        assert exp.company == "Acme"
        assert exp.role == "Engineer"
        assert exp.start == "2023-01"
        assert exp.end == "2024-06"
        assert len(exp.highlights) == 2

    def test_site_project_construction(self) -> None:
        proj = SiteProject(
            name="WeatherApp",
            description="Real-time forecasting",
            url="https://example.com",
            tech_tags=["python", "fastapi"],
        )
        assert proj.name == "WeatherApp"
        assert proj.url == "https://example.com"
        assert "python" in proj.tech_tags

    def test_site_skill_construction(self) -> None:
        skill = SiteSkill(name="Python", proficiency=9)
        assert skill.name == "Python"
        assert skill.proficiency == 9

        skill_no_prof = SiteSkill(name="Rust")
        assert skill_no_prof.proficiency is None

    def test_job_site_data_is_frozen(self) -> None:
        data = JobSiteData(company="Acme", role="Engineer", summary="Summary")
        with pytest.raises(dataclasses.FrozenInstanceError):
            data.company = "Other"  # type: ignore[misc]

    def test_site_experience_is_frozen(self) -> None:
        exp = SiteExperience(
            company="Acme", role="Dev", start="2023", end="2024"
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            exp.company = "Other"  # type: ignore[misc]


# ---- Generator integration tests ----


class TestSelectSiteContent:
    def test_returns_populated_job_site_data(self, tmp_path: Path) -> None:
        """select_site_content returns a JobSiteData with content from the store."""
        store = _make_store(tmp_path)

        posting = _make_doc(
            tmp_path,
            name="acme-posting",
            kind="job_posting",
            tags=["python", "forecasting", "kubernetes"],
            body="We need python forecasting and kubernetes expertise.",
            company="Acme",
            role="Senior Engineer",
        )
        experience = _make_doc(
            tmp_path,
            name="prev-experience",
            kind="experience",
            tags=["python", "forecasting"],
            body="- Built forecasting pipeline\n- Deployed to production",
            company="PrevCo",
            role="Engineer",
            metadata={"start": "2021-01", "end": "2023-12"},
        )
        skill = _make_doc(
            tmp_path,
            name="python-skill",
            kind="skill",
            tags=["python"],
            body="Expert python developer with 10 years experience.",
        )
        story = _make_doc(
            tmp_path,
            name="forecasting-story",
            kind="story",
            tags=["forecasting"],
            body="Improved forecast accuracy by 30 percent at PrevCo.",
        )

        store.upsert_document(posting)
        store.upsert_document(experience)
        store.upsert_document(skill)
        store.upsert_document(story)

        result = select_site_content(
            store, Path(posting.path), resume_path=Path("/tmp/resume.pdf")
        )

        assert isinstance(result, JobSiteData)
        assert result.company == "Acme"
        assert result.role == "Senior Engineer"
        assert result.resume_path == Path("/tmp/resume.pdf")
        assert result.generated_at is not None

        # At least one experience should be present
        assert len(result.experiences) >= 1
        # Skill doc should produce a SiteSkill
        assert len(result.skills) >= 1
        assert any(s.name == "python-skill" for s in result.skills)

        store.close()

    def test_content_limits_respected(self, tmp_path: Path) -> None:
        """Max limits on experiences, skills, projects are enforced."""
        store = _make_store(tmp_path)

        posting = _make_doc(
            tmp_path,
            name="limit-posting",
            kind="job_posting",
            tags=["python", "cloud", "automation", "monitoring"],
            body=(
                "python cloud automation monitoring deployment "
                "orchestration scaling resilience observability"
            ),
            company="BigCo",
            role="Platform Engineer",
        )
        store.upsert_document(posting)

        # Insert more experiences than the limit
        for i in range(8):
            doc = _make_doc(
                tmp_path,
                name=f"exp-{i}",
                kind="experience",
                tags=["python", "cloud"],
                body=f"python cloud automation work item {i}",
                company=f"Company{i}",
                role="Engineer",
            )
            store.upsert_document(doc)

        # Insert more skills than the limit
        for i in range(15):
            doc = _make_doc(
                tmp_path,
                name=f"skill-{i}",
                kind="skill",
                tags=["python"],
                body=f"python automation skill number {i}",
            )
            store.upsert_document(doc)

        result = select_site_content(
            store,
            Path(posting.path),
            max_experiences=2,
            max_projects=3,
            max_skills=5,
        )

        assert len(result.experiences) <= 2
        assert len(result.projects) <= 3
        assert len(result.skills) <= 5

        store.close()

    def test_empty_store_returns_empty_lists(self, tmp_path: Path) -> None:
        """An empty store (with just the posting) yields empty content lists."""
        store = _make_store(tmp_path)

        posting = _make_doc(
            tmp_path,
            name="lonely-posting",
            kind="job_posting",
            tags=["python"],
            body="Looking for a python developer.",
            company="Solo",
            role="Dev",
        )
        store.upsert_document(posting)

        result = select_site_content(store, Path(posting.path))

        assert isinstance(result, JobSiteData)
        assert result.company == "Solo"
        assert result.role == "Dev"
        assert result.experiences == []
        assert result.projects == []
        assert result.skills == []
        assert result.summary == ""

        store.close()

    def test_accomplishments_merged_into_experiences(
        self, tmp_path: Path
    ) -> None:
        """Accomplishment highlights get merged into matching experience entries."""
        store = _make_store(tmp_path)

        posting = _make_doc(
            tmp_path,
            name="merge-posting",
            kind="job_posting",
            tags=["analytics", "python"],
            body="analytics python dashboard reporting",
            company="DataCo",
            role="Analyst",
        )
        experience = _make_doc(
            tmp_path,
            name="dataco-experience",
            kind="experience",
            tags=["analytics", "python"],
            body="- Analyzed customer data\n- Built dashboards",
            company="DataCo",
            role="Data Analyst",
            metadata={"start": "2022-03", "end": "2024-01"},
        )
        accomplishment = _make_doc(
            tmp_path,
            name="dataco-accomplishment",
            kind="accomplishment",
            tags=["analytics"],
            body="- Reduced reporting latency by 40 percent",
            company="DataCo",
        )

        store.upsert_document(posting)
        store.upsert_document(experience)
        store.upsert_document(accomplishment)

        result = select_site_content(store, Path(posting.path))

        # The DataCo experience should exist and contain merged highlights
        dataco_exps = [
            e for e in result.experiences if e.company == "DataCo"
        ]
        assert len(dataco_exps) >= 1
        all_highlights = []
        for exp in dataco_exps:
            all_highlights.extend(exp.highlights)
        # Original experience highlights plus the accomplishment
        assert any("Analyzed" in h for h in all_highlights)
        assert any("Reduced" in h for h in all_highlights)

        store.close()

    def test_resume_path_default_none(self, tmp_path: Path) -> None:
        """When no resume_path is given, it defaults to None."""
        store = _make_store(tmp_path)

        posting = _make_doc(
            tmp_path,
            name="no-resume-posting",
            kind="job_posting",
            tags=["python"],
            body="python developer role",
            company="NoCo",
            role="Dev",
        )
        store.upsert_document(posting)

        result = select_site_content(store, Path(posting.path))
        assert result.resume_path is None

        store.close()
