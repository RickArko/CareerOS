"""Tests for ad-hoc job URL importing."""

from __future__ import annotations

from pathlib import Path

from careeros.career.finder.url_import import (
    collect_job_urls,
    normalize_job_url,
    parse_job_posting,
)


def test_normalize_linkedin_urls() -> None:
    assert (
        normalize_job_url(
            "https://www.linkedin.com/jobs/view/4365388094/?trackingId=abc"
        )
        == "https://www.linkedin.com/jobs/view/4365388094/"
    )
    assert (
        normalize_job_url(
            "https://www.linkedin.com/jobs/collections/similar-jobs/"
            "?currentJobId=4398703243&referenceJobId=4399407626"
        )
        == "https://www.linkedin.com/jobs/view/4398703243/"
    )


def test_collect_job_urls_from_file_deduplicates(tmp_path: Path) -> None:
    path = tmp_path / "linkedin-post.yml"
    path.write_text(
        """
        URLS:
          # expired
          # https://www.linkedin.com/jobs/view/1111111111/?trackingId=old
          https://www.linkedin.com/jobs/view/4365388094/?trackingId=abc
          https://www.linkedin.com/jobs/collections/similar-jobs/?currentJobId=4365388094
          - https://jobs.example.com/roles/123 # keep
        """,
        encoding="utf-8",
    )

    urls = collect_job_urls([], from_file=path)

    assert urls == [
        "https://www.linkedin.com/jobs/view/4365388094/",
        "https://jobs.example.com/roles/123",
    ]


def test_parse_job_posting_from_json_ld() -> None:
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "JobPosting",
          "title": "Senior Data Scientist",
          "description": "<p>Build forecasting systems.</p><p>Work with Python.</p>",
          "datePosted": "2026-04-18T12:00:00Z",
          "employmentType": ["FULL_TIME"],
          "jobLocationType": "TELECOMMUTE",
          "jobLocation": {
            "@type": "Place",
            "address": {
              "@type": "PostalAddress",
              "addressLocality": "San Francisco",
              "addressRegion": "CA"
            }
          },
          "hiringOrganization": {
            "@type": "Organization",
            "name": "Acme Corp"
          },
          "identifier": {
            "@type": "PropertyValue",
            "value": "ACME-123"
          },
          "baseSalary": {
            "@type": "MonetaryAmount",
            "currency": "USD",
            "value": {
              "@type": "QuantitativeValue",
              "minValue": 180000,
              "maxValue": 220000,
              "unitText": "YEAR"
            }
          }
        }
        </script>
      </head>
    </html>
    """

    job = parse_job_posting("https://www.linkedin.com/jobs/view/4365388094/", html)

    assert job.source == "linkedin"
    assert job.source_id == "ACME-123"
    assert job.title == "Senior Data Scientist"
    assert job.company == "Acme Corp"
    assert job.location == "San Francisco, CA"
    assert job.remote is True
    assert job.posted_date == "2026-04-18"
    assert "forecasting systems" in job.description
    assert job.salary_range == "USD 180,000-220,000/year"
    assert "employment:full-time" in job.tags


def test_parse_job_posting_from_metadata_fallback() -> None:
    html = """
    <html>
      <head>
        <title>Principal ML Engineer at Beta Labs | LinkedIn</title>
        <meta property="og:description" content="Remote role based in Chicago, IL leading ML platform work." />
        <link rel="canonical" href="https://www.linkedin.com/jobs/view/4402638560/?trackingId=abc" />
      </head>
    </html>
    """

    job = parse_job_posting("https://www.linkedin.com/jobs/view/4402638560/", html)

    assert job.source == "linkedin"
    assert job.source_id == "4402638560"
    assert job.title == "Principal ML Engineer"
    assert job.company == "Beta Labs"
    assert job.location == "Chicago, IL"
    assert job.remote is True
    assert "ML platform work" in job.description


def test_parse_job_posting_stub_on_fail() -> None:
    html = """
    <html>
      <head>
        <link rel="canonical" href="https://www.linkedin.com/jobs/view/4402638560/?trackingId=abc" />
      </head>
    </html>
    """

    job = parse_job_posting(
        "https://www.linkedin.com/jobs/view/4402638560/",
        html,
        allow_stub=True,
    )

    assert job.source == "linkedin"
    assert job.source_id == "4402638560"
    assert job.company == "LinkedIn"
    assert "Imported Job 4402638560" in job.title
    assert "stub-import" in job.tags
    assert "Review URL" in job.description
