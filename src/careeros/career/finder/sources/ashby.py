"""Ashby job board API adapter."""

from __future__ import annotations

import html
import json
import re
import urllib.request
from typing import Any

from ..models import DiscoveredJob, FinderConfig, SourceConfig
from .base import SourceError, register_source

_BOARD_URL = (
    "https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return html.unescape(_HTML_TAG_RE.sub("", text)).strip()


def _fetch_json(url: str) -> Any:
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
        raise SourceError(f"Ashby request failed: {exc}") from exc


@register_source
class AshbySource:
    """Adapter for the Ashby public job board API."""

    @property
    def name(self) -> str:
        return "ashby"

    def search(
        self,
        config: SourceConfig,
        finder_config: FinderConfig,
    ) -> list[DiscoveredJob]:
        boards = _boards_from_config(config)
        jobs: list[DiscoveredJob] = []

        for board in boards:
            url = _BOARD_URL.format(board=board)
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
            errors.append("ashby: no boards configured (set extra.boards)")
        return errors


def _boards_from_config(config: SourceConfig) -> list[str]:
    raw = config.extra.get("boards", [])
    if isinstance(raw, str):
        return [b.strip() for b in raw.split(",") if b.strip()]
    if isinstance(raw, list):
        return [str(b).strip() for b in raw if str(b).strip()]
    return []


def _map_job(item: dict[str, Any], board: str) -> DiscoveredJob:
    location = str(item.get("location", ""))
    department = str(item.get("department", ""))
    employment_type = str(item.get("employmentType", ""))
    workplace_type = str(item.get("workplaceType", ""))

    # Prefer plain-text description, fall back to HTML.
    description = str(item.get("descriptionPlain", ""))
    if not description:
        description = _strip_html(str(item.get("description", "")))

    tags = ["source:ashby"]
    if department:
        tags.append(department.lower())
    if employment_type:
        tags.append(employment_type.lower())

    remote = workplace_type.lower() == "remote" or "remote" in location.lower()

    salary = ""
    compensation = item.get("compensation")
    if isinstance(compensation, dict):
        comp_parts: list[str] = []
        for comp_range in compensation.get("compensationTierSummary") or []:
            if not isinstance(comp_range, dict):
                continue
            low = comp_range.get("min", "")
            high = comp_range.get("max", "")
            currency = comp_range.get("currency", "USD")
            title = comp_range.get("title", "")
            if low or high:
                comp_parts.append(f"{title}: {currency} {low}–{high}")
        salary = "; ".join(comp_parts)

    return DiscoveredJob(
        source="ashby",
        source_id=f"ashby-{board}-{item.get('id', '')}",
        title=str(item.get("title", "")),
        company=board,
        url=str(item.get("jobUrl", "")),
        location=location,
        remote=remote,
        description=description,
        salary_range=salary,
        posted_date=str(item.get("publishedAt", "")),
        tags=tags,
        raw_data=item,
    )
