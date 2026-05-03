"""Greenhouse job board API adapter."""

from __future__ import annotations

import html
import json
import re
import urllib.request
from typing import Any

from ..models import DiscoveredJob, FinderConfig, SourceConfig
from .base import SourceError, register_source

_BOARDS_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    """Remove HTML tags and decode entities."""
    return html.unescape(_HTML_TAG_RE.sub("", text)).strip()


def _fetch_json(url: str) -> Any:
    """GET *url* and parse the response as JSON."""
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "CareerOS-Finder/0.1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        raise SourceError(f"Greenhouse request failed: {exc}") from exc


@register_source
class GreenhouseSource:
    """Adapter for the Greenhouse public job board API."""

    @property
    def name(self) -> str:
        return "greenhouse"

    def search(
        self,
        config: SourceConfig,
        finder_config: FinderConfig,
    ) -> list[DiscoveredJob]:
        boards = _boards_from_config(config)
        jobs: list[DiscoveredJob] = []

        for board in boards:
            url = _BOARDS_URL.format(board=board)
            data = _fetch_json(url)
            for item in data.get("jobs", []):
                jobs.append(_map_job(item, board))
                if len(jobs) >= finder_config.max_results_per_source:
                    return jobs

        return jobs

    def validate_config(self, config: SourceConfig) -> list[str]:
        errors: list[str] = []
        boards = _boards_from_config(config)
        if not boards:
            errors.append("greenhouse: no boards configured (set extra.boards)")
        return errors


def _boards_from_config(config: SourceConfig) -> list[str]:
    raw = config.extra.get("boards", [])
    if isinstance(raw, str):
        return [b.strip() for b in raw.split(",") if b.strip()]
    if isinstance(raw, list):
        return [str(b).strip() for b in raw if str(b).strip()]
    return []


def _map_job(item: dict[str, Any], board: str) -> DiscoveredJob:
    location_name = ""
    loc = item.get("location")
    if isinstance(loc, dict):
        location_name = str(loc.get("name", ""))

    description = _strip_html(str(item.get("content", "")))

    departments = item.get("departments", [])
    tags = [str(d.get("name", "")) for d in departments if d.get("name")]
    tags.append("source:greenhouse")

    salary = ""
    pay_ranges = item.get("pay_input_ranges", [])
    if pay_ranges and isinstance(pay_ranges, list):
        pr = pay_ranges[0]
        min_val = pr.get("min_value", "")
        max_val = pr.get("max_value", "")
        currency = pr.get("currency_type", "USD")
        if min_val or max_val:
            salary = f"{currency} {min_val}–{max_val}"

    return DiscoveredJob(
        source="greenhouse",
        source_id=f"greenhouse-{board}-{item.get('id', '')}",
        title=str(item.get("title", "")),
        company=board,
        url=str(item.get("absolute_url", "")),
        location=location_name,
        remote="remote" in location_name.lower(),
        description=description,
        salary_range=salary,
        posted_date=str(item.get("updated_at", "")),
        tags=tags,
        raw_data=item,
    )
