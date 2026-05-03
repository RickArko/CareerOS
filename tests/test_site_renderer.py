"""Tests for careeros.career.site.renderer."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest

from careeros.career.site.models import (
    JobSiteData,
    SiteExperience,
    SiteProject,
    SiteSkill,
)
from careeros.career.site.renderer import render_job_site


@pytest.fixture()
def sample_data() -> JobSiteData:
    """Minimal but realistic JobSiteData for use across tests."""

    return JobSiteData(
        company="TestCorp",
        role="Senior Engineer",
        summary="Test summary text",
        experiences=[
            SiteExperience(
                company="Acme",
                role="Dev",
                start="2020",
                end="2023",
                highlights=["Built things"],
            ),
        ],
        projects=[
            SiteProject(
                name="MyProject",
                description="A project",
                url="https://github.com/test",
                tech_tags=["Python"],
            ),
        ],
        skills=[SiteSkill(name="Python", proficiency=90)],
        resume_path=None,
        generated_at=datetime(2026, 3, 17),
    )


# ── Core rendering ──────────────────────────────────────────────


def test_render_produces_index_html(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """render_job_site writes index.html containing expected content."""

    result = render_job_site(sample_data, tmp_path)

    assert result == tmp_path / "index.html"
    assert result.exists()

    html = result.read_text(encoding="utf-8")
    assert "TestCorp" in html
    assert "Senior Engineer" in html
    assert "Test summary text" in html
    assert "Acme" in html
    assert "MyProject" in html
    assert "Python" in html


# ── CSS inlining ────────────────────────────────────────────────


def test_css_is_inlined(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """CSS content is embedded in a <style> tag, not linked externally."""

    index = render_job_site(sample_data, tmp_path)
    html = index.read_text(encoding="utf-8")

    # The style.css file contains these tokens.
    assert "max-width" in html
    assert "font-family" in html

    # CSS lives inside a <style> block.
    assert "<style>" in html

    # No external stylesheet reference.
    assert '<link rel="stylesheet"' not in html


# ── Resume PDF handling ─────────────────────────────────────────


def test_resume_pdf_copied(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """When a resume_pdf file exists it is copied into output_dir."""

    fake_pdf = tmp_path / "source" / "resume.pdf"
    fake_pdf.parent.mkdir(parents=True)
    fake_pdf.write_bytes(b"%PDF-1.4 fake content")

    output_dir = tmp_path / "site"
    render_job_site(sample_data, output_dir, resume_pdf=fake_pdf)

    copied = output_dir / "resume.pdf"
    assert copied.exists()
    assert copied.read_bytes() == b"%PDF-1.4 fake content"


def test_resume_link_hidden_when_no_pdf(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """Without a resume_pdf the download link must not appear."""

    index = render_job_site(sample_data, tmp_path)
    html = index.read_text(encoding="utf-8")

    assert "Download Resume" not in html
    assert "resume.pdf" not in html


# ── No unexpected external URLs ─────────────────────────────────

_ALLOWED_EXTERNAL_DOMAINS = {
    "example.com",
    "github.com",
    "linkedin.com",
}


def test_no_external_urls(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """Rendered HTML must not reference external resources beyond allowlisted outbound links."""

    index = render_job_site(sample_data, tmp_path)
    html = index.read_text(encoding="utf-8")

    # Find every http(s) URL in the output.
    urls = re.findall(r"https?://[^\s\"'<>]+", html)

    for url in urls:
        assert any(
            domain in url for domain in _ALLOWED_EXTERNAL_DOMAINS
        ), f"Unexpected external URL in rendered HTML: {url}"


# ── Resume link present when PDF provided ───────────────────────


def test_resume_link_present_when_pdf_provided(
    sample_data: JobSiteData, tmp_path: Path
) -> None:
    """When a resume_pdf is supplied the rendered HTML includes the download link."""

    fake_pdf = tmp_path / "my_resume.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 test")

    output_dir = tmp_path / "out"
    index = render_job_site(sample_data, output_dir, resume_pdf=fake_pdf)
    html = index.read_text(encoding="utf-8")

    assert "resume.pdf" in html
    assert "Download Resume" in html
