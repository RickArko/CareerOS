"""End-to-end tests for the site generation pipeline.

These tests exercise the full flow: content selection, HTML rendering,
local deployment, and registry lifecycle management.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from careeros.career.models import CareerDocument
from careeros.career.site.deployer import deploy_local
from careeros.career.site.models import (
    JobSiteData,
    SiteDeployment,
    SiteExperience,
    SiteProject,
    SiteSkill,
)
from careeros.career.site.registry import SiteRegistry
from careeros.career.site.renderer import render_job_site
from careeros.career.store import CareerStore

# ------------------------------------------------------------------
# Helpers (mirrors _make_doc pattern from test_site_generator.py)
# ------------------------------------------------------------------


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
    """Build a CareerDocument rooted under tmp_path."""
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
    """Create a fresh CareerStore backed by a temp-dir SQLite file."""
    return CareerStore(path=tmp_path / "career.db")


def _seed_store(
    tmp_path: Path,
) -> tuple[CareerStore, CareerDocument]:
    """Populate a store with a posting and several profile documents.

    Returns the store and the posting document (for path reference).
    """
    store = _make_store(tmp_path)

    posting = _make_doc(
        tmp_path,
        name="acme-posting",
        kind="job_posting",
        tags=["python", "forecasting", "kubernetes", "ml"],
        body=(
            "We need a senior engineer with expertise in python, "
            "forecasting, kubernetes, and machine learning."
        ),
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
    skill_py = _make_doc(
        tmp_path,
        name="python-skill",
        kind="skill",
        tags=["python"],
        body="Expert python developer with 10 years experience.",
    )
    skill_k8s = _make_doc(
        tmp_path,
        name="kubernetes-skill",
        kind="skill",
        tags=["kubernetes"],
        body="Kubernetes orchestration and deployment.",
    )
    story = _make_doc(
        tmp_path,
        name="forecasting-story",
        kind="story",
        tags=["forecasting"],
        body="Improved forecast accuracy by 30 percent at PrevCo.",
    )

    for doc in [posting, experience, skill_py, skill_k8s, story]:
        store.upsert_document(doc)

    return store, posting


def _full_site_data() -> JobSiteData:
    """Build a fully populated JobSiteData for template validation tests."""
    return JobSiteData(
        company="WidgetCo",
        role="Staff ML Engineer",
        summary="Seasoned ML engineer with deep forecasting expertise.",
        experiences=[
            SiteExperience(
                company="PrevCo",
                role="Senior Engineer",
                start="2021-01",
                end="2023-12",
                highlights=[
                    "Built forecasting pipeline",
                    "Deployed to production",
                ],
            ),
            SiteExperience(
                company="OldCo",
                role="Data Scientist",
                start="2018-06",
                end="2020-12",
                highlights=["Developed ML models"],
            ),
        ],
        projects=[
            SiteProject(
                name="ForecastLib",
                description="Open source forecasting toolkit",
                url="https://github.com/testuser/forecastlib",
                tech_tags=["python", "pytorch"],
            ),
        ],
        skills=[
            SiteSkill(name="Python"),
            SiteSkill(name="Kubernetes"),
            SiteSkill(name="Machine Learning"),
        ],
        generated_at=datetime(2026, 3, 17, tzinfo=timezone.utc),
    )


# ------------------------------------------------------------------
# 1. test_e2e_generate_site
# ------------------------------------------------------------------


class TestE2EGenerateSite:
    """Full pipeline: store -> select_site_content -> render_job_site."""

    def test_e2e_generate_site(self, tmp_path: Path) -> None:
        """Generate a site from a seeded store and verify the output HTML."""
        from careeros.career.site.generator import select_site_content

        store, posting = _seed_store(tmp_path)
        posting_path = Path(posting.path)

        # Write the posting markdown so the briefing engine can read it
        posting_path.parent.mkdir(parents=True, exist_ok=True)
        posting_path.write_text(posting.body, encoding="utf-8")

        data = select_site_content(store, posting_path)
        output_dir = tmp_path / "site_output"
        index_path = render_job_site(data, output_dir)
        store.close()

        # index.html must exist
        assert index_path.exists()
        assert index_path.name == "index.html"

        html = index_path.read_text(encoding="utf-8")

        # Company and role appear in output
        assert "Acme" in html
        assert "Senior Engineer" in html

        # Experience content should be present
        assert len(data.experiences) >= 1
        for exp in data.experiences:
            assert exp.company in html

        # Skill names should appear (raw or prettified as a tag)
        assert len(data.skills) >= 1
        for skill in data.skills:
            raw = skill.name
            prettified = " ".join(part.capitalize() for part in raw.replace("_", "-").split("-"))
            assert raw in html or prettified in html, f"Expected {raw!r} or {prettified!r} in html"

        # CSS is embedded
        assert "<style>" in html
        assert '<link rel="stylesheet"' not in html

        # No unrendered Jinja2 variables
        assert "{{" not in html
        assert "{%" not in html


# ------------------------------------------------------------------
# 2. test_e2e_generate_with_resume
# ------------------------------------------------------------------


class TestE2EGenerateWithResume:
    """Full pipeline with a resume PDF attached."""

    def test_e2e_generate_with_resume(self, tmp_path: Path) -> None:
        """Resume PDF is copied and linked in the generated HTML."""
        from careeros.career.site.generator import select_site_content

        store, posting = _seed_store(tmp_path)
        posting_path = Path(posting.path)
        posting_path.parent.mkdir(parents=True, exist_ok=True)
        posting_path.write_text(posting.body, encoding="utf-8")

        # Create a fake resume PDF
        resume_pdf = tmp_path / "resume_source" / "resume.pdf"
        resume_pdf.parent.mkdir(parents=True, exist_ok=True)
        resume_pdf.write_bytes(b"%PDF-1.4 fake resume content")

        data = select_site_content(store, posting_path, resume_path=resume_pdf)
        output_dir = tmp_path / "site_with_resume"
        render_job_site(data, output_dir, resume_pdf=resume_pdf)
        store.close()

        # resume.pdf should be copied to the output directory
        copied_resume = output_dir / "resume.pdf"
        assert copied_resume.exists()
        assert copied_resume.read_bytes() == b"%PDF-1.4 fake resume content"

        # HTML should contain a download link
        html = (output_dir / "index.html").read_text(encoding="utf-8")
        assert "resume.pdf" in html
        assert "Download Resume" in html


# ------------------------------------------------------------------
# 3. test_e2e_deploy_lifecycle
# ------------------------------------------------------------------


class TestE2EDeployLifecycle:
    """Deploy locally, register, list, revoke, and verify state."""

    def test_e2e_deploy_lifecycle(self, tmp_path: Path) -> None:
        """Full deploy -> list -> revoke -> verify lifecycle."""
        # Step 1: Render a site using pre-built data
        data = _full_site_data()
        site_dir = tmp_path / "rendered_site"
        render_job_site(data, site_dir)
        assert (site_dir / "index.html").exists()

        # Step 2: Deploy locally
        serve_dir = tmp_path / "serve"
        token = secrets.token_urlsafe(16)
        url = deploy_local(site_dir, token, serve_dir)

        assert url.startswith("file://")
        deployed_index = serve_dir / "j" / token / "index.html"
        assert deployed_index.exists()

        # Step 3: Register in SiteRegistry
        now = datetime.now(timezone.utc)
        deployment = SiteDeployment(
            token=token,
            company=data.company,
            role=data.role,
            url=url,
            created_at=now,
            expires_at=now + timedelta(days=7),
            status="active",
            local_path=site_dir,
        )
        registry = SiteRegistry(tmp_path / "sites.db")
        registry.register(deployment)

        # Step 4: Verify list_active returns the deployment
        active = registry.list_active()
        assert len(active) == 1
        assert active[0].token == token
        assert active[0].company == "WidgetCo"
        assert active[0].status == "active"

        # Step 5: Revoke the deployment
        registry.revoke(token)

        # Step 6: Verify list_active returns empty
        active_after_revoke = registry.list_active()
        assert len(active_after_revoke) == 0

        # Step 7: Verify get() shows status "revoked"
        revoked = registry.get(token)
        assert revoked is not None
        assert revoked.status == "revoked"

        registry.close()


# ------------------------------------------------------------------
# 4. test_e2e_template_validation
# ------------------------------------------------------------------

_ALLOWED_EXTERNAL_DOMAINS = {
    "github.com",
    "linkedin.com",
    "example.com",
}


class TestE2ETemplateValidation:
    """Validate the rendered HTML meets quality standards."""

    def test_e2e_template_validation(self, tmp_path: Path) -> None:
        """Rendered site must be valid HTML5 with no template artifacts."""
        data = _full_site_data()
        output_dir = tmp_path / "validation_site"
        index_path = render_job_site(data, output_dir)
        html = index_path.read_text(encoding="utf-8")

        # Valid HTML5: starts with DOCTYPE
        assert html.strip().startswith("<!DOCTYPE html>")

        # No unrendered Jinja2 template variables
        assert "{{" not in html
        assert "{%" not in html

        # No external URLs except allowed domains
        urls = re.findall(r"https?://[^\s\"'<>]+", html)
        for url in urls:
            assert any(domain in url for domain in _ALLOWED_EXTERNAL_DOMAINS), (
                f"Unexpected external URL in rendered HTML: {url}"
            )

        # <style> block present (CSS inlined)
        assert "<style>" in html

        # No <link> stylesheet references
        assert '<link rel="stylesheet"' not in html


# ------------------------------------------------------------------
# 5. test_existing_career_commands_still_work
# ------------------------------------------------------------------


class TestExistingCareerCommands:
    """Regression: site module must not break existing CLI structure."""

    def test_career_group_exists(self) -> None:
        """The root app has a 'career' command group registered."""
        from careeros.cli import app

        # Typer registers sub-apps as groups; collect registered names
        group_names = []
        for group in getattr(app, "registered_groups", []):
            typer_instance = getattr(group, "typer_instance", None)
            if typer_instance is not None:
                info = getattr(typer_instance, "info", None)
                name = getattr(info, "name", None)
                if name:
                    group_names.append(name)

        assert "career" in group_names

    def test_site_subgroup_registered(self) -> None:
        """The career app has a 'site' subgroup registered."""
        from careeros.career.cli import app as career_app

        group_names = []
        for group in getattr(career_app, "registered_groups", []):
            typer_instance = getattr(group, "typer_instance", None)
            if typer_instance is not None:
                info = getattr(typer_instance, "info", None)
                name = getattr(info, "name", None)
                if name:
                    group_names.append(name)

        assert "site" in group_names

    def test_site_commands_available(self) -> None:
        """The site subgroup exposes expected commands."""
        from careeros.career.site.cli import site_app

        # Collect registered command names
        command_names = []
        for cmd in getattr(site_app, "registered_commands", []):
            callback = getattr(cmd, "callback", None)
            if callback is not None:
                name = getattr(callback, "__name__", "")
                command_names.append(name)

        # The site app should have generate, deploy, list, revoke, preview
        assert "site_generate" in command_names
        assert "site_deploy" in command_names
        assert "list_sites" in command_names
        assert "site_revoke" in command_names
