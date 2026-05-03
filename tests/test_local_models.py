"""Tests for local group data models."""

from __future__ import annotations

import pytest

from careeros.career.local.models import (
    AreaConfig,
    LocalConfig,
    LocalEvent,
    LocalGroup,
    TravelWindow,
)


def test_local_group_defaults() -> None:
    g = LocalGroup(slug="sdpy", name="SDPy", area="SD")
    assert g.slug == "sdpy"
    assert g.name == "SDPy"
    assert g.area == "SD"
    assert g.platform == "meetup"
    assert g.cadence == "monthly"
    assert g.status == "active"
    assert g.focus == []
    assert g.tags == []
    assert g.last_checked  # non-empty ISO string


def test_local_group_with_fields() -> None:
    g = LocalGroup(
        slug="chipy",
        name="ChiPy",
        area="CHI",
        city="Chicago",
        state="IL",
        platform="meetup",
        platform_url="https://meetup.com/ChiPy-Org",
        website="https://chipy.org",
        size=5000,
        cadence="monthly",
        focus=["python", "community"],
        relevance=["networking"],
        tags=["local", "python"],
    )
    assert g.city == "Chicago"
    assert g.size == 5000
    assert "python" in g.focus
    assert g.website == "https://chipy.org"


def test_local_group_frozen() -> None:
    g = LocalGroup(slug="test", name="Test", area="SD")
    with pytest.raises(AttributeError):
        g.name = "Changed"  # type: ignore[misc]


def test_area_config() -> None:
    ac = AreaConfig(code="SD", label="San Diego", lat=32.7157, lon=-117.1611)
    assert ac.radius_mi == 50
    assert ac.code == "SD"


def test_area_config_custom_radius() -> None:
    ac = AreaConfig(code="CHI", label="Chicago", lat=41.8781, lon=-87.6298, radius_mi=100)
    assert ac.radius_mi == 100


def test_travel_window() -> None:
    tw = TravelWindow(area="CHI", from_date="2026-05-01", to_date="2026-05-10", reason="ChiPy trip")
    assert tw.area == "CHI"
    assert tw.from_date == "2026-05-01"


def test_local_config_defaults() -> None:
    config = LocalConfig()
    assert config.home_areas == []
    assert config.areas == {}
    assert config.travel == []
    assert config.watch_groups == []


def test_local_config_with_data() -> None:
    ac = AreaConfig(code="SD", label="San Diego")
    tw = TravelWindow(area="CHI", from_date="2026-05-01", to_date="2026-05-10")
    config = LocalConfig(
        home_areas=["SD"],
        areas={"SD": ac},
        travel=[tw],
        watch_groups=["chipy"],
    )
    assert "SD" in config.areas
    assert len(config.travel) == 1
    assert config.watch_groups == ["chipy"]


def test_local_event_construction() -> None:
    ev = LocalEvent(
        group_slug="sdpy",
        group_name="SDPy",
        area="SD",
        title="Monthly Meetup",
        start="2026-04-05T18:00:00+00:00",
        end="2026-04-05T20:00:00+00:00",
        location="SD Python HQ",
        url="https://meetup.com/pythonsd/events/123",
    )
    assert ev.title == "Monthly Meetup"
    assert ev.group_slug == "sdpy"
    assert ev.area == "SD"
    assert ev.description == ""
