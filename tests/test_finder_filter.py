"""Tests for relevance scoring and filtering."""

from __future__ import annotations

from careeros.career.finder.filter import filter_jobs, score_job
from careeros.career.finder.models import DiscoveredJob, ProfileQuery


def _make_job(title: str = "Engineer", description: str = "") -> DiscoveredJob:
    return DiscoveredJob(
        source="test",
        source_id="test-1",
        title=title,
        company="acme",
        url="https://example.com",
        description=description,
    )


def test_score_job_returns_scored_job() -> None:
    job = _make_job(
        title="Senior Python Engineer",
        description="Build python services with kubernetes and docker",
    )
    query = ProfileQuery(
        terms=["python", "kubernetes", "docker"],
        titles=["Senior Engineer"],
        skills=["python"],
    )
    scored = score_job(job, query)
    assert scored.relevance_score > 0.0
    assert scored.relevance_score <= 1.0
    assert len(scored.matched_terms) > 0


def test_score_zero_for_no_overlap() -> None:
    job = _make_job(title="Marketing Manager", description="Lead marketing campaigns")
    query = ProfileQuery(
        terms=["python", "kubernetes"],
        titles=["Engineer"],
        skills=["docker"],
    )
    scored = score_job(job, query)
    assert scored.relevance_score == 0.0
    assert scored.matched_terms == []


def test_filter_jobs_respects_threshold() -> None:
    good = _make_job(
        title="Python Engineer", description="python kubernetes docker cloud"
    )
    bad = _make_job(title="Chef", description="cooking and baking")

    query = ProfileQuery(
        terms=["python", "kubernetes", "docker", "cloud"],
        titles=["Engineer"],
        skills=["python"],
    )
    results = filter_jobs([good, bad], query, min_relevance=0.01)
    # Only the matching job should pass the threshold.
    assert all(s.relevance_score >= 0.01 for s in results)
    titles = [s.job.title for s in results]
    assert "Python Engineer" in titles


def test_filter_jobs_sorted_by_score() -> None:
    job_a = _make_job(title="Python Engineer", description="python")
    job_b = _make_job(
        title="Senior Python Engineer",
        description="python kubernetes docker cloud infrastructure",
    )
    query = ProfileQuery(
        terms=["python", "kubernetes", "docker", "cloud", "infrastructure"],
        titles=["Senior Engineer"],
        skills=["python"],
    )
    results = filter_jobs([job_a, job_b], query, min_relevance=0.0)
    if len(results) >= 2:
        assert results[0].relevance_score >= results[1].relevance_score


def test_score_normalised_to_max_1() -> None:
    job = _make_job(
        title="Python Engineer",
        description="python python python python python",
    )
    query = ProfileQuery(terms=["python"], titles=[], skills=[])
    scored = score_job(job, query)
    assert scored.relevance_score <= 1.0


def test_empty_profile_gives_zero() -> None:
    job = _make_job(title="Engineer", description="anything")
    query = ProfileQuery()
    scored = score_job(job, query)
    assert scored.relevance_score == 0.0
