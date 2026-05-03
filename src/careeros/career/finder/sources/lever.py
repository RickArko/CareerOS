"""Lever job board API adapter."""

from __future__ import annotations

import html
import json
import re
import urllib.request
from typing import Any

from ..models import DiscoveredJob, FinderConfig, SourceConfig
from .base import SourceError, register_source

_POSTINGS_URL = "https://api.lever.co/v0/postings/{company}"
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
        raise SourceError(f"Lever request failed: {exc}") from exc


@register_source
class LeverSource:
    """Adapter for the Lever public postings API."""

    @property
    def name(self) -> str:
        return "lever"

    def search(
        self,
        config: SourceConfig,
        finder_config: FinderConfig,
    ) -> list[DiscoveredJob]:
        companies = _companies_from_config(config)
        jobs: list[DiscoveredJob] = []

        for company in companies:
            url = _POSTINGS_URL.format(company=company)
            data = _fetch_json(url)
            if not isinstance(data, list):
                continue
            for item in data:
                jobs.append(_map_job(item, company))
                if len(jobs) >= finder_config.max_results_per_source:
                    return jobs

        return jobs

    def validate_config(self, config: SourceConfig) -> list[str]:
        errors: list[str] = []
        companies = _companies_from_config(config)
        if not companies:
            errors.append("lever: no companies configured (set extra.companies)")
        return errors


def _companies_from_config(config: SourceConfig) -> list[str]:
    raw = config.extra.get("companies", [])
    if isinstance(raw, str):
        return [c.strip() for c in raw.split(",") if c.strip()]
    if isinstance(raw, list):
        return [str(c).strip() for c in raw if str(c).strip()]
    return []


def _map_job(item: dict[str, Any], company_slug: str) -> DiscoveredJob:
    categories = item.get("categories", {})
    location = str(categories.get("location", ""))
    commitment = str(categories.get("commitment", ""))
    team = str(categories.get("team", ""))

    # Build description from description + lists.
    desc_html = str(item.get("descriptionPlain", ""))
    if not desc_html:
        desc_html = _strip_html(str(item.get("description", "")))

    lists_parts: list[str] = []
    for lst in item.get("lists", []):
        section_text = str(lst.get("text", ""))
        content = _strip_html(str(lst.get("content", "")))
        if section_text:
            lists_parts.append(f"{section_text}\n{content}")
    full_description = desc_html
    if lists_parts:
        full_description += "\n\n" + "\n\n".join(lists_parts)

    tags = ["source:lever"]
    if team:
        tags.append(team.lower())
    if commitment:
        tags.append(commitment.lower())

    salary = ""
    salary_range = item.get("salaryRange", {})
    if isinstance(salary_range, dict) and salary_range:
        min_val = salary_range.get("min", "")
        max_val = salary_range.get("max", "")
        currency = salary_range.get("currency", "USD")
        if min_val or max_val:
            salary = f"{currency} {min_val}–{max_val}"

    return DiscoveredJob(
        source="lever",
        source_id=f"lever-{company_slug}-{item.get('id', '')}",
        title=str(item.get("text", "")),
        company=company_slug,
        url=str(item.get("hostedUrl", "")),
        location=location,
        remote="remote" in location.lower(),
        description=full_description,
        salary_range=salary,
        posted_date=str(item.get("createdAt", "")),
        tags=tags,
        raw_data=item,
    )
