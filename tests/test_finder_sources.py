"""Tests for source protocol, registry, and mock HTTP responses."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from careeros.career.finder.models import FinderConfig, SourceConfig
from careeros.career.finder.sources.base import (
    JobSource,
    SourceError,
    get_source,
    list_sources,
)


def test_sources_registered() -> None:
    """All three built-in sources should be registered."""
    registry = list_sources()
    assert "greenhouse" in registry
    assert "lever" in registry
    assert "ashby" in registry


def test_get_source_returns_instance() -> None:
    source = get_source("greenhouse")
    assert isinstance(source, JobSource)
    assert source.name == "greenhouse"


def test_get_source_unknown_raises() -> None:
    try:
        get_source("nonexistent")
        raise AssertionError("expected SourceError")
    except SourceError as exc:
        assert "nonexistent" in str(exc)


def test_validate_config_no_boards() -> None:
    source = get_source("greenhouse")
    errors = source.validate_config(SourceConfig(name="greenhouse"))
    assert len(errors) > 0
    assert "boards" in errors[0]


def test_validate_config_with_boards() -> None:
    source = get_source("greenhouse")
    cfg = SourceConfig(name="greenhouse", extra={"boards": ["airbnb"]})
    errors = source.validate_config(cfg)
    assert errors == []


# ---------------------------------------------------------------------------
# Greenhouse mock test
# ---------------------------------------------------------------------------


def _mock_greenhouse_response() -> bytes:
    return json.dumps(
        {
            "jobs": [
                {
                    "id": 123,
                    "title": "Software Engineer",
                    "updated_at": "2026-01-15T10:00:00Z",
                    "location": {"name": "San Francisco, CA"},
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                    "content": "<p>Build things with Python.</p>",
                    "departments": [{"name": "Engineering"}],
                }
            ]
        }
    ).encode()


def test_greenhouse_search_mock() -> None:
    mock_resp = MagicMock()
    mock_resp.read.return_value = _mock_greenhouse_response()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)

    with patch(
        "careeros.career.finder.sources.greenhouse.urllib.request.urlopen",
        return_value=mock_resp,
    ):
        source = get_source("greenhouse")
        cfg = SourceConfig(name="greenhouse", extra={"boards": ["acme"]})
        finder_cfg = FinderConfig()
        jobs = source.search(cfg, finder_cfg)

    assert len(jobs) == 1
    assert jobs[0].title == "Software Engineer"
    assert jobs[0].source == "greenhouse"
    assert "acme" in jobs[0].source_id


# ---------------------------------------------------------------------------
# Lever mock test
# ---------------------------------------------------------------------------


def _mock_lever_response() -> bytes:
    return json.dumps(
        [
            {
                "id": "abc-123",
                "text": "Product Manager",
                "categories": {
                    "location": "Remote",
                    "commitment": "Full-time",
                    "team": "Product",
                },
                "descriptionPlain": "Lead product strategy.",
                "hostedUrl": "https://jobs.lever.co/beta/abc-123",
                "lists": [],
                "createdAt": 1705305600000,
            }
        ]
    ).encode()


def test_lever_search_mock() -> None:
    mock_resp = MagicMock()
    mock_resp.read.return_value = _mock_lever_response()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)

    with patch(
        "careeros.career.finder.sources.lever.urllib.request.urlopen",
        return_value=mock_resp,
    ):
        source = get_source("lever")
        cfg = SourceConfig(name="lever", extra={"companies": ["beta"]})
        finder_cfg = FinderConfig()
        jobs = source.search(cfg, finder_cfg)

    assert len(jobs) == 1
    assert jobs[0].title == "Product Manager"
    assert jobs[0].source == "lever"
    assert jobs[0].remote is True


# ---------------------------------------------------------------------------
# Ashby mock test
# ---------------------------------------------------------------------------


def _mock_ashby_response() -> bytes:
    return json.dumps(
        {
            "jobs": [
                {
                    "id": "job-456",
                    "title": "Backend Engineer",
                    "location": "New York, NY",
                    "department": "Engineering",
                    "team": "Platform",
                    "employmentType": "FullTime",
                    "workplaceType": "Hybrid",
                    "descriptionPlain": "Build backend services.",
                    "jobUrl": "https://jobs.ashbyhq.com/gamma/job-456",
                    "publishedAt": "2026-01-20T08:00:00Z",
                }
            ]
        }
    ).encode()


def test_ashby_search_mock() -> None:
    mock_resp = MagicMock()
    mock_resp.read.return_value = _mock_ashby_response()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)

    with patch(
        "careeros.career.finder.sources.ashby.urllib.request.urlopen",
        return_value=mock_resp,
    ):
        source = get_source("ashby")
        cfg = SourceConfig(name="ashby", extra={"boards": ["gamma"]})
        finder_cfg = FinderConfig()
        jobs = source.search(cfg, finder_cfg)

    assert len(jobs) == 1
    assert jobs[0].title == "Backend Engineer"
    assert jobs[0].source == "ashby"
    assert jobs[0].remote is False


# ---------------------------------------------------------------------------
# Lever validate
# ---------------------------------------------------------------------------


def test_lever_validate_no_companies() -> None:
    source = get_source("lever")
    errors = source.validate_config(SourceConfig(name="lever"))
    assert len(errors) > 0


def test_ashby_validate_no_boards() -> None:
    source = get_source("ashby")
    errors = source.validate_config(SourceConfig(name="ashby"))
    assert len(errors) > 0
