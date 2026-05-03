"""Tests for local group iCal event fetching and parsing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from careeros.career.local.events import (
    _ical_url_from_platform,
    _parse_events,
    _parse_ical_datetime,
    fetch_group_events,
)
from careeros.career.local.models import LocalEvent

runner = CliRunner()

_SAMPLE_ICAL = """\
BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
DTSTART:20260405T180000Z
DTEND:20260405T200000Z
SUMMARY:Monthly Python Meetup
LOCATION:SD Python HQ\\, Downtown
URL:https://www.meetup.com/pythonsd/events/12345
DESCRIPTION:Join us for talks and networking.
END:VEVENT
BEGIN:VEVENT
DTSTART:20260412T183000Z
DTEND:20260412T203000Z
SUMMARY:ML Workshop
LOCATION:UCSD Campus
URL:https://www.meetup.com/sd-ml/events/67890
DESCRIPTION:Hands-on ML workshop.
END:VEVENT
END:VCALENDAR
"""

_EMPTY_ICAL = """\
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//Test//EN
END:VCALENDAR
"""


def test_parse_events_basic() -> None:
    events = _parse_events(
        _SAMPLE_ICAL, group_slug="sdpy", group_name="SDPy", area="SD"
    )
    assert len(events) == 2
    assert events[0].title == "Monthly Python Meetup"
    assert events[0].group_slug == "sdpy"
    assert events[0].area == "SD"
    assert "SD Python HQ" in events[0].location
    assert events[0].url == "https://www.meetup.com/pythonsd/events/12345"
    assert events[1].title == "ML Workshop"


def test_parse_events_empty() -> None:
    events = _parse_events(_EMPTY_ICAL)
    assert events == []


def test_parse_events_no_summary_skipped() -> None:
    ical = """\
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20260405T180000Z
LOCATION:Somewhere
END:VEVENT
END:VCALENDAR
"""
    events = _parse_events(ical)
    assert events == []


def test_parse_ical_datetime_utc() -> None:
    result = _parse_ical_datetime("20260405T180000Z")
    assert "2026-04-05" in result
    assert "18:00:00" in result


def test_parse_ical_datetime_local() -> None:
    result = _parse_ical_datetime("20260405T180000")
    assert "2026-04-05" in result


def test_parse_ical_datetime_date_only() -> None:
    result = _parse_ical_datetime("20260405")
    assert "2026-04-05" in result


def test_ical_url_from_meetup() -> None:
    url = _ical_url_from_platform("meetup", "https://meetup.com/pythonsd")
    assert url == "https://www.meetup.com/pythonsd/events/ical/"


def test_ical_url_from_meetup_www() -> None:
    url = _ical_url_from_platform("meetup", "https://www.meetup.com/pythonsd/")
    assert url == "https://www.meetup.com/pythonsd/events/ical/"


def test_ical_url_from_meetup_with_events() -> None:
    url = _ical_url_from_platform("meetup", "https://www.meetup.com/pythonsd/events")
    assert url == "https://www.meetup.com/pythonsd/events/ical/"


def test_ical_url_from_eventbrite_organizer() -> None:
    url = _ical_url_from_platform(
        "eventbrite", "https://www.eventbrite.com/o/sd-python-12345"
    )
    assert url == "https://www.eventbrite.com/o/sd-python-12345/ical/"


def test_ical_url_from_eventbrite_event() -> None:
    url = _ical_url_from_platform(
        "eventbrite", "https://eventbrite.com/e/ml-workshop-tickets-67890"
    )
    assert url == "https://www.eventbrite.com/e/ml-workshop-tickets-67890/ical/"


def test_ical_url_from_eventbrite_no_path_returns_none() -> None:
    assert _ical_url_from_platform("eventbrite", "https://eventbrite.com/") is None


def test_ical_url_non_meetup_returns_none() -> None:
    assert _ical_url_from_platform("lu.ma", "https://lu.ma/sd-ai") is None
    assert _ical_url_from_platform("discord", "https://discord.gg/abc") is None
    assert _ical_url_from_platform("meetup", "") is None
    assert _ical_url_from_platform("eventbrite", "") is None


def test_fetch_group_events_filters_past() -> None:
    # Events in 2020 should be filtered out.
    old_ical = """\
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20200101T180000Z
DTEND:20200101T200000Z
SUMMARY:Old Event
END:VEVENT
END:VCALENDAR
"""
    with patch(
        "careeros.career.local.events._fetch_ical", return_value=old_ical
    ):
        events = fetch_group_events(
            {"platform": "meetup", "platform_url": "https://meetup.com/test"},
            days_ahead=60,
        )
    assert events == []


def test_fetch_group_events_returns_future() -> None:
    # Use a far-future event.
    future_ical = """\
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20280101T180000Z
DTEND:20280101T200000Z
SUMMARY:Future Event
URL:https://meetup.com/test/events/999
END:VEVENT
END:VCALENDAR
"""
    with patch(
        "careeros.career.local.events._fetch_ical", return_value=future_ical
    ):
        events = fetch_group_events(
            {
                "platform": "meetup",
                "platform_url": "https://meetup.com/test",
                "name": "Test Group",
                "area": "SD",
            },
            days_ahead=36500,  # ~100 years
        )
    assert len(events) == 1
    assert events[0].title == "Future Event"
    assert events[0].group_name == "Test Group"


def test_fetch_group_events_http_error() -> None:
    from urllib.error import HTTPError

    def _raise(*_a: object, **_kw: object) -> str:
        raise HTTPError("url", 404, "Not Found", {}, None)  # type: ignore[arg-type]

    with patch("careeros.career.local.events._fetch_ical", side_effect=_raise):
        events = fetch_group_events(
            {"platform": "meetup", "platform_url": "https://meetup.com/test"},
        )
    assert events == []


def test_unfold_ical_line_continuations() -> None:
    from careeros.career.local.events import _unfold_ical

    text = "DESCRIPTION:This is a long\r\n line that wraps"
    assert _unfold_ical(text) == "DESCRIPTION:This is a longline that wraps"


def _seed_group(root: Path, area: str, slug: str, name: str, platform_url: str) -> None:
    group_dir = root / "local" / area / slug
    group_dir.mkdir(parents=True, exist_ok=True)
    (group_dir / "group.md").write_text(
        f"""\
---
title: "{name}"
kind: local_group
name: "{name}"
area: {area}
platform: meetup
platform_url: {platform_url}
status: active
---
# {name}
""",
        encoding="utf-8",
    )


def test_upcoming_cli_no_groups(tmp_path: Path) -> None:
    from careeros.career.local.cli import app

    result = runner.invoke(app, ["upcoming", "--root", str(tmp_path)])
    assert result.exit_code == 0
    assert "No local groups found" in result.output


def test_upcoming_cli_with_mock(tmp_path: Path) -> None:
    from careeros.career.local.cli import app

    _seed_group(tmp_path, "SD", "sdpy", "SDPy", "https://meetup.com/pythonsd")

    future_ical = """\
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20280601T180000Z
DTEND:20280601T200000Z
SUMMARY:June Python Meetup
LOCATION:SD Downtown
URL:https://meetup.com/pythonsd/events/999
END:VEVENT
END:VCALENDAR
"""
    with patch(
        "careeros.career.local.events._fetch_ical", return_value=future_ical
    ):
        result = runner.invoke(
            app, ["upcoming", "--root", str(tmp_path), "--days", "36500"]
        )
    assert result.exit_code == 0
    assert "June Python Meetup" in result.output
