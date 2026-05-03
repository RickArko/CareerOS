"""Tests for finder data models."""

from __future__ import annotations

from careeros.career.finder.models import (
    DiscoveredJob,
    FinderConfig,
    ProfileQuery,
    ScoredJob,
    SearchRun,
    SourceConfig,
)


def test_source_config_defaults() -> None:
    cfg = SourceConfig(name="test")
    assert cfg.name == "test"
    assert cfg.enabled is True
    assert cfg.base_url == ""
    assert cfg.extra == {}


def test_source_config_frozen() -> None:
    cfg = SourceConfig(name="test")
    try:
        cfg.name = "other"  # type: ignore[misc]
        raise AssertionError("expected FrozenInstanceError")
    except AttributeError:
        pass


def test_finder_config_defaults() -> None:
    cfg = FinderConfig()
    assert cfg.min_relevance == 0.3
    assert cfg.max_results_per_source == 25
    assert cfg.remote_ok is True
    assert cfg.sources == []
    assert cfg.keywords_override == []


def test_discovered_job_construction() -> None:
    job = DiscoveredJob(
        source="greenhouse",
        source_id="gh-abc-123",
        title="Engineer",
        company="acme",
        url="https://example.com/job",
    )
    assert job.source == "greenhouse"
    assert job.title == "Engineer"
    assert job.company == "acme"
    assert job.remote is False
    assert job.tags == []
    assert job.discovered_at  # auto-generated


def test_discovered_job_frozen() -> None:
    job = DiscoveredJob(
        source="lever",
        source_id="lv-1",
        title="PM",
        company="beta",
        url="https://example.com",
    )
    try:
        job.title = "other"  # type: ignore[misc]
        raise AssertionError("expected FrozenInstanceError")
    except AttributeError:
        pass


def test_scored_job_defaults() -> None:
    job = DiscoveredJob(
        source="ashby",
        source_id="ash-1",
        title="Designer",
        company="gamma",
        url="https://example.com",
    )
    scored = ScoredJob(job=job)
    assert scored.relevance_score == 0.0
    assert scored.matched_terms == []
    assert scored.unmatched_terms == []


def test_search_run_defaults() -> None:
    run = SearchRun(run_id="abc123")
    assert run.run_id == "abc123"
    assert run.total_found == 0
    assert run.total_saved == 0
    assert run.started_at  # auto-generated


def test_profile_query_defaults() -> None:
    pq = ProfileQuery()
    assert pq.terms == []
    assert pq.titles == []
    assert pq.skills == []
    assert pq.companies == []


def test_profile_query_with_data() -> None:
    pq = ProfileQuery(
        terms=["python", "cloud"],
        titles=["Engineer"],
        skills=["kubernetes"],
        companies=["Acme"],
    )
    assert len(pq.terms) == 2
    assert pq.titles == ["Engineer"]
