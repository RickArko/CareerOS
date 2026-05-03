"""Import ad-hoc job posting URLs into discovered-job records."""

from __future__ import annotations

import json
import re
import urllib.request
from html import unescape
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit, urlunsplit

from .models import DiscoveredJob
from .sources.base import SourceError

_USER_AGENT = "CareerOS-Finder/1.0"

_URL_RE = re.compile(r"https?://[^\s<>()\"']+")
_JSON_LD_RE = re.compile(
    r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_CANONICAL_RE = re.compile(
    r"<link[^>]+rel=[\"']canonical[\"'][^>]+href=[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
_META_PATTERNS = (
    "<meta[^>]+(?:property|name)=[\"']{name}[\"'][^>]+content=[\"']([^\"']*)[\"']",
    "<meta[^>]+content=[\"']([^\"']*)[\"'][^>]+(?:property|name)=[\"']{name}[\"']",
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


def collect_job_urls(
    urls: list[str],
    *,
    from_file: Path | None = None,
) -> list[str]:
    """Collect, normalise, and de-duplicate URLs from args and an optional file."""
    collected: list[str] = []
    seen: set[str] = set()

    raw_inputs = list(urls)
    if from_file is not None:
        raw_inputs.extend(_load_urls_from_file(from_file.expanduser()))

    for raw in raw_inputs:
        candidates = _URL_RE.findall(raw)
        if not candidates and raw.strip().startswith(("http://", "https://")):
            candidates = [raw.strip()]

        for candidate in candidates:
            normalised = normalize_job_url(candidate)
            if not normalised or normalised in seen:
                continue
            seen.add(normalised)
            collected.append(normalised)

    return collected


def _load_urls_from_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yml", ".yaml"}:
        return _load_yaml_like_urls(text)
    return [text]


def _load_yaml_like_urls(text: str) -> list[str]:
    lines = text.splitlines()
    urls: list[str] = []
    in_urls_block = False

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not in_urls_block:
            if stripped == "URLS:":
                in_urls_block = True
                continue
            return [text]

        candidate = ""
        if stripped.startswith("- "):
            candidate = stripped[2:].strip()
        elif line[:1].isspace() and stripped.startswith(("http://", "https://")):
            candidate = stripped
        else:
            raise SourceError(
                "Invalid URLS block in YAML file. Use `URLS:` with indented URLs "
                "or `- https://...` list items; comments may start with `#`."
            )

        candidate = _strip_inline_comment(candidate)
        if candidate:
            urls.append(candidate)

    return urls if in_urls_block else [text]


def _strip_inline_comment(text: str) -> str:
    head, _, _tail = text.partition(" #")
    return head.strip()


def normalize_job_url(url: str) -> str:
    """Canonicalise known job URL formats for stable imports."""
    stripped = url.strip().rstrip(".,)")
    parts = urlsplit(stripped)
    if not parts.scheme or not parts.netloc:
        return stripped

    host = parts.netloc.lower()

    if host.endswith("linkedin.com"):
        job_id = _extract_linkedin_job_id(parts)
        if job_id:
            return f"https://www.linkedin.com/jobs/view/{job_id}/"
        return urlunsplit(("https", "www.linkedin.com", parts.path, parts.query, ""))

    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def import_job_posting(url: str, *, allow_stub: bool = False) -> DiscoveredJob:
    """Fetch a public job page and convert it into a discovered-job record."""
    normalised_url = normalize_job_url(url)
    html = fetch_job_page(normalised_url)
    return parse_job_posting(normalised_url, html, allow_stub=allow_stub)


def fetch_job_page(url: str) -> str:
    """Fetch raw HTML for a public job page."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        raise SourceError(f"{url} returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise SourceError(f"could not fetch {url}: {exc}") from exc


def parse_job_posting(
    url: str, html: str, *, allow_stub: bool = False
) -> DiscoveredJob:
    """Extract job metadata from HTML, preferring JSON-LD JobPosting blocks."""
    job_data = _extract_job_posting_json_ld(html)
    if job_data is not None:
        job = _from_json_ld(url, job_data)
        if job.title and job.company:
            return job

    return _from_metadata(url, html, allow_stub=allow_stub)


def _extract_linkedin_job_id(parts: Any) -> str:
    path_match = re.search(r"/jobs/view/(\d+)", parts.path)
    if path_match:
        return path_match.group(1)

    if "/jobs/collections/" in parts.path:
        params = parse_qs(parts.query)
        for key in ("currentJobId", "referenceJobId", "originToLandingJobPostings"):
            values = params.get(key, [])
            if values and values[0].isdigit():
                return values[0]

    return ""


def _extract_job_posting_json_ld(html: str) -> dict[str, Any] | None:
    for match in _JSON_LD_RE.finditer(html):
        raw = match.group(1).strip()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for node in _iter_json_nodes(payload):
            if _is_job_posting(node):
                return node
    return None


def _iter_json_nodes(payload: Any) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    if isinstance(payload, dict):
        nodes.append(payload)
        graph = payload.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                nodes.extend(_iter_json_nodes(item))
    elif isinstance(payload, list):
        for item in payload:
            nodes.extend(_iter_json_nodes(item))
    return nodes


def _is_job_posting(node: dict[str, Any]) -> bool:
    raw_type = node.get("@type", "")
    if isinstance(raw_type, list):
        types = [str(item) for item in raw_type]
    else:
        types = [str(raw_type)]
    return any(item.split("/")[-1].lower() == "jobposting" for item in types)


def _from_json_ld(url: str, job_data: dict[str, Any]) -> DiscoveredJob:
    title = _string(job_data.get("title"))
    company = _extract_company(job_data)
    location, remote = _extract_location(job_data)
    description = _clean_text(_string(job_data.get("description")))
    salary = _extract_salary(job_data.get("baseSalary"))
    posted_date = _string(job_data.get("datePosted")).split("T")[0]
    source = _source_name(url)
    source_id = _extract_source_id(url, job_data)
    employment_types = [
        _string(item) for item in _as_list(job_data.get("employmentType"))
    ]

    return DiscoveredJob(
        source=source,
        source_id=source_id,
        title=title,
        company=company,
        url=_string(job_data.get("url")) or url,
        location=location,
        remote=remote,
        description=description,
        salary_range=salary,
        posted_date=posted_date,
        tags=_build_tags(source, employment_types),
        raw_data=job_data,
    )


def _from_metadata(url: str, html: str, *, allow_stub: bool = False) -> DiscoveredJob:
    fields = _extract_metadata_fields(url, html)

    if fields["title"] and fields["company"]:
        return DiscoveredJob(
            source=str(fields["source"]),
            source_id=str(fields["source_id"]),
            title=str(fields["title"]),
            company=str(fields["company"]),
            url=str(fields["url"]),
            location=str(fields["location"]),
            remote=bool(fields["remote"]),
            description=str(fields["description"]),
            tags=_build_tags(str(fields["source"]), []),
        )

    if allow_stub:
        return _build_stub_job(fields)

    raise SourceError(
        f"could not extract a complete job posting from {url}; "
        "try the direct ATS page if LinkedIn blocks the public HTML"
    )


def _extract_metadata_fields(url: str, html: str) -> dict[str, object]:
    title = _meta_content(html, "og:title") or _extract_title(html)
    title = _clean_title(title)
    company = ""
    if " at " in title:
        title, company = [part.strip() for part in title.split(" at ", 1)]

    description = _meta_content(html, "og:description") or _meta_content(
        html, "description"
    )
    description = _clean_text(description)

    canonical = _extract_canonical(html) or url
    canonical = normalize_job_url(canonical)
    source = _source_name(canonical)
    source_id = _extract_source_id(canonical, {})
    location = _extract_location_text(html, description)
    remote = "remote" in f"{title} {description} {location}".lower()

    return {
        "title": title,
        "company": company,
        "description": description,
        "url": canonical,
        "source": source,
        "source_id": source_id,
        "location": location,
        "remote": remote,
    }


def _build_stub_job(fields: dict[str, object]) -> DiscoveredJob:
    url = str(fields["url"])
    source = str(fields["source"])
    source_id = str(fields["source_id"])
    raw_title = str(fields["title"])
    raw_company = str(fields["company"])
    location = str(fields["location"])
    remote = bool(fields["remote"])
    original_description = str(fields["description"])

    company = raw_company or _guess_company_name(url)
    title = raw_title or f"Imported Job {source_id or 'unknown'}"
    if source_id and (not raw_title or not raw_company):
        title = f"{title} [{source_id}]"

    notes = [
        "Imported as a review stub because full job details could not be extracted automatically.",
        f"Review URL: {url}",
    ]
    if original_description:
        notes.extend(["", "Partial page summary:", original_description])

    tags = _build_tags(source, [])
    tags.extend(["stub-import", "needs-review"])

    return DiscoveredJob(
        source=source,
        source_id=source_id,
        title=title,
        company=company,
        url=url,
        location=location,
        remote=remote,
        description="\n".join(notes).strip(),
        tags=list(dict.fromkeys(tags)),
        raw_data={
            "stub": True,
            "partial_title": raw_title,
            "partial_company": raw_company,
        },
    )


def _extract_company(job_data: dict[str, Any]) -> str:
    org = job_data.get("hiringOrganization")
    if isinstance(org, dict):
        return _string(org.get("name"))
    if isinstance(org, str):
        return org.strip()
    return ""


def _extract_location(job_data: dict[str, Any]) -> tuple[str, bool]:
    remote = _string(job_data.get("jobLocationType")).upper() == "TELECOMMUTE"
    labels: list[str] = []

    for item in _as_list(job_data.get("jobLocation")):
        if not isinstance(item, dict):
            continue
        label = _address_label(item.get("address", item))
        if label:
            labels.append(label)

    for item in _as_list(job_data.get("applicantLocationRequirements")):
        if isinstance(item, dict):
            label = _address_label(item.get("address", item)) or _string(
                item.get("name")
            )
        else:
            label = _string(item)
        if label:
            labels.append(label)

    deduped = list(dict.fromkeys(label for label in labels if label))
    location = "; ".join(deduped)
    if remote and not location:
        location = "Remote"
    return location, remote


def _address_label(address: Any) -> str:
    if not isinstance(address, dict):
        return _string(address)

    locality = _string(address.get("addressLocality"))
    region = _string(address.get("addressRegion"))
    country = _string(address.get("addressCountry"))

    city_region = ", ".join(part for part in (locality, region) if part)
    if city_region:
        return city_region
    return ", ".join(part for part in (locality, country) if part)


def _extract_salary(base_salary: Any) -> str:
    if not isinstance(base_salary, dict):
        return ""

    currency = _string(base_salary.get("currency"))
    value = base_salary.get("value")
    if isinstance(value, dict):
        min_value = _format_number(value.get("minValue"))
        max_value = _format_number(value.get("maxValue"))
        unit = _string(value.get("unitText")).lower()
        if min_value and max_value:
            salary = f"{currency} {min_value}-{max_value}".strip()
        else:
            salary = f"{currency} {min_value or max_value}".strip()
        if salary and unit:
            return f"{salary}/{unit}"
        return salary

    amount = _format_number(value)
    if amount:
        return f"{currency} {amount}".strip()
    return ""


def _format_number(value: Any) -> str:
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return value
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return ""


def _build_tags(source: str, employment_types: list[str]) -> list[str]:
    tags = [f"source:{source}"]
    for employment_type in employment_types:
        cleaned = re.sub(r"[^a-z0-9]+", "-", employment_type.lower()).strip("-")
        if cleaned:
            tags.append(f"employment:{cleaned}")
    return list(dict.fromkeys(tags))


def _extract_source_id(url: str, job_data: dict[str, Any]) -> str:
    identifier = job_data.get("identifier")
    if isinstance(identifier, dict):
        value = _string(identifier.get("value"))
        if value:
            return value
    if isinstance(identifier, str) and identifier.strip():
        return identifier.strip()

    parts = urlsplit(url)
    if parts.netloc.endswith("linkedin.com"):
        job_id = _extract_linkedin_job_id(parts)
        if job_id:
            return job_id

    slug = parts.path.rstrip("/").split("/")[-1]
    return slug or parts.netloc


def _source_name(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return "manual"
    return host.split(".")[0]


def _guess_company_name(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    parts = [part for part in host.split(".") if part]
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"}:
        base = parts[-3]
    elif len(parts) >= 2:
        base = parts[-2]
    elif parts:
        base = parts[0]
    else:
        return "Unknown Company"

    special = {
        "linkedin": "LinkedIn",
        "dat": "DAT",
    }
    if base in special:
        return special[base]

    return base.replace("-", " ").title()


def _meta_content(html: str, name: str) -> str:
    for pattern in _META_PATTERNS:
        match = re.search(
            pattern.format(name=re.escape(name)),
            html,
            re.IGNORECASE | re.DOTALL,
        )
        if match:
            return unescape(match.group(1).strip())
    return ""


def _extract_title(html: str) -> str:
    match = _TITLE_RE.search(html)
    return unescape(match.group(1).strip()) if match else ""


def _extract_canonical(html: str) -> str:
    match = _CANONICAL_RE.search(html)
    return match.group(1).strip() if match else ""


def _clean_title(text: str) -> str:
    cleaned = unescape(text).strip()
    cleaned = re.sub(r"\s*[|\-]\s*LinkedIn\s*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _extract_location_text(html: str, description: str) -> str:
    for key in (
        "jobLocation",
        "location",
        "formattedLocation",
        "job-location",
    ):
        match = re.search(rf'"{key}"\s*:\s*"([^"]+)"', html)
        if match:
            return unescape(match.group(1))

    match = re.search(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)*,\s*[A-Z]{2})\b", description)
    return match.group(1) if match else ""


def _clean_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"</p>", "\n\n", cleaned, flags=re.IGNORECASE)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = unescape(cleaned)
    cleaned = cleaned.replace("\r", "")
    cleaned = re.sub(r"[ \t]*\n[ \t]*", "\n", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned)
    cleaned = _NEWLINES_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return [_string(item) if not isinstance(item, dict) else item for item in value]
    if value is None:
        return []
    return [_string(value) if not isinstance(value, dict) else value]


def _string(value: Any) -> str:
    return str(value).strip() if value is not None else ""
