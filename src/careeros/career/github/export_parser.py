"""Parse GitHub data export archives into typed dataclasses.

GitHub account data exports (requested at github.com/settings/admin) arrive as
tar.gz or ZIP archives containing JSON files. This module mirrors the pattern
established by ``linkedin/parser.py`` — the export archive is the primary data
source, with API and git-log data layered on later.

Missing files produce empty lists and log warnings rather than exceptions.
Commits and per-repo language stats are *not* populated here — they come from
the git scanner (T1.2) and API enrichment (T1.3) respectively.
"""

from __future__ import annotations

import json
import logging
import tarfile
import zipfile
from pathlib import Path
from typing import Protocol

from .models import GitHubContribution, GitHubProfile, GitHubRepo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Archive abstraction
# ---------------------------------------------------------------------------


class _ArchiveReader(Protocol):
    """Minimal interface shared by our tar/zip wrappers."""

    def names(self) -> list[str]: ...
    def read(self, name: str) -> bytes: ...


class _TarReader:
    """Wrap a ``tarfile.TarFile`` behind ``_ArchiveReader``."""

    def __init__(self, tf: tarfile.TarFile) -> None:
        self._tf = tf

    def names(self) -> list[str]:
        return [m.name for m in self._tf.getmembers() if m.isfile()]

    def read(self, name: str) -> bytes:
        f = self._tf.extractfile(name)
        if f is None:
            return b""
        return f.read()


class _ZipReader:
    """Wrap a ``zipfile.ZipFile`` behind ``_ArchiveReader``."""

    def __init__(self, zf: zipfile.ZipFile) -> None:
        self._zf = zf

    def names(self) -> list[str]:
        return [n for n in self._zf.namelist() if not n.endswith("/")]

    def read(self, name: str) -> bytes:
        return self._zf.read(name)


# ---------------------------------------------------------------------------
# File discovery helpers
# ---------------------------------------------------------------------------


def _find_file(names: list[str], patterns: list[str]) -> str | None:
    """Find a file in the archive by matching filename patterns.

    Searches for an exact basename match regardless of directory nesting,
    so ``data/export/user.json`` will match pattern ``user.json``.

    Tries each pattern in order; returns the first match or ``None``.
    """
    for pattern in patterns:
        # Exact match first
        for name in names:
            if name == pattern:
                return name
        # Then match by basename (handles arbitrary nesting)
        for name in names:
            basename = name.rsplit("/", 1)[-1]
            if basename == pattern:
                return name
    return None


def _find_files_in_dir(
    names: list[str], dir_patterns: list[str], suffix: str = ".json"
) -> list[str]:
    """Find all files within a directory matching ``dir_patterns``.

    A name matches if any segment of its path equals one of the directory
    patterns and the file ends with ``suffix``.
    """
    matches: list[str] = []
    for name in names:
        if not name.endswith(suffix):
            continue
        parts = name.split("/")
        # Check if any path segment matches a dir pattern
        for part in parts[:-1]:  # exclude the filename itself
            if part in dir_patterns:
                matches.append(name)
                break
    return matches


def _read_json(
    reader: _ArchiveReader,
    names: list[str],
    patterns: list[str],
    *,
    label: str = "file",
) -> dict | list | None:
    """Read and parse a JSON file from the archive.

    Returns ``None`` (with a warning) when the file is not found or cannot
    be decoded.
    """
    target = _find_file(names, patterns)
    if target is None:
        logger.warning("GitHub export: %s not found (tried %s)", label, patterns)
        return None
    try:
        raw = reader.read(target)
        return json.loads(raw)  # type: ignore[no-any-return]
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("GitHub export: failed to parse %s: %s", target, exc)
        return None


def _read_json_dir(
    reader: _ArchiveReader,
    names: list[str],
    dir_patterns: list[str],
    *,
    label: str = "directory",
) -> list[dict]:
    """Read all JSON files in matching directories, returning a flat list.

    Each file is expected to contain either a single JSON object (dict) or
    a JSON array. Arrays are flattened into the result list.
    """
    targets = _find_files_in_dir(names, dir_patterns)
    if not targets:
        logger.warning(
            "GitHub export: %s not found (tried dirs %s)", label, dir_patterns
        )
        return []
    results: list[dict] = []
    for target in targets:
        try:
            raw = reader.read(target)
            data = json.loads(raw)
            if isinstance(data, list):
                results.extend(d for d in data if isinstance(d, dict))
            elif isinstance(data, dict):
                results.append(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.warning("GitHub export: failed to parse %s: %s", target, exc)
    return results


# ---------------------------------------------------------------------------
# Section parsers
# ---------------------------------------------------------------------------


def _parse_profile(data: dict) -> dict:
    """Extract profile fields from user.json data.

    The export format may place profile data under various keys. We handle
    both a flat structure (top-level fields) and one nested under a "user"
    or list-of-users wrapper.
    """
    # Unwrap if top-level is a list (some exports provide [{ ... }])
    if isinstance(data, list):
        data = data[0] if data else {}

    # Unwrap nested "user" key
    if "user" in data and isinstance(data["user"], dict):
        data = data["user"]

    def _s(key: str) -> str:
        val = data.get(key, "")
        return str(val).strip() if val is not None else ""

    def _i(key: str) -> int:
        val = data.get(key, 0)
        if isinstance(val, int):
            return val
        try:
            return int(val)
        except (ValueError, TypeError):
            return 0

    return {
        "username": _s("login"),
        "name": _s("name"),
        "bio": _s("bio"),
        "company": _s("company"),
        "location": _s("location"),
        "blog": _s("blog"),
        "twitter": _s("twitter_username"),
        "public_repos": _i("public_repos"),
        "followers": _i("followers"),
        "following": _i("following"),
        "created_at": _s("created_at"),
        "avatar_url": _s("avatar_url"),
    }


def _get_int(data: dict, key: str) -> int:
    """Safely extract an integer value from a dict."""
    val = data.get(key, 0)
    if isinstance(val, int):
        return val
    try:
        return int(val)
    except (ValueError, TypeError):
        return 0


def _parse_repositories(repo_data: list[dict]) -> list[GitHubRepo]:
    """Parse repository metadata JSONs into ``GitHubRepo`` list.

    Sets ``has_local_clone=False`` and ``languages={}`` — both are enriched
    later by the git scanner and API client respectively.
    """
    repos: list[GitHubRepo] = []
    for raw in repo_data:
        # Handle both top-level dict and nested structures
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name", "")).strip()
        if not name:
            continue

        full_name = str(raw.get("full_name", "")).strip()
        if not full_name:
            # Derive from owner + name if possible
            owner = ""
            owner_data = raw.get("owner")
            if isinstance(owner_data, dict):
                owner = str(owner_data.get("login", "")).strip()
            full_name = f"{owner}/{name}" if owner else name

        topics_raw = raw.get("topics", [])
        topics = [str(t) for t in topics_raw] if isinstance(topics_raw, list) else []

        license_raw = raw.get("license")
        license_name = ""
        if isinstance(license_raw, dict):
            license_name = str(license_raw.get("spdx_id", "")).strip()
        elif isinstance(license_raw, str):
            license_name = license_raw.strip()

        visibility = str(raw.get("visibility", "")).strip()
        if not visibility:
            # Older exports use "private" boolean instead of "visibility"
            is_private = raw.get("private", False)
            visibility = "private" if is_private else "public"

        repos.append(
            GitHubRepo(
                name=name,
                full_name=full_name,
                description=str(raw.get("description", "") or "").strip(),
                url=str(raw.get("html_url", "") or "").strip(),
                language=str(raw.get("language", "") or "").strip(),
                languages={},
                topics=topics,
                stars=_get_int(raw, "stargazers_count"),
                forks=_get_int(raw, "forks_count"),
                is_fork=bool(raw.get("fork", False)),
                created_at=str(raw.get("created_at", "") or "").strip(),
                updated_at=str(raw.get("updated_at", "") or "").strip(),
                pushed_at=str(raw.get("pushed_at", "") or "").strip(),
                default_branch=str(raw.get("default_branch", "main") or "main").strip(),
                visibility=visibility,
                license=license_name,
                size_kb=_get_int(raw, "size"),
                has_local_clone=False,
                local_path="",
            )
        )
    return repos


def _parse_contributions(
    issues: list[dict], prs: list[dict]
) -> list[GitHubContribution]:
    """Parse issue and pull-request JSONs into ``GitHubContribution`` list."""
    contributions: list[GitHubContribution] = []

    for raw in issues:
        if not isinstance(raw, dict):
            continue
        repo = _extract_repo_from_url(
            str(raw.get("repository_url", raw.get("url", "")))
        )
        labels_raw = raw.get("labels", [])
        labels: list[str] = []
        if isinstance(labels_raw, list):
            for lbl in labels_raw:
                if isinstance(lbl, dict):
                    labels.append(str(lbl.get("name", "")))
                elif isinstance(lbl, str):
                    labels.append(lbl)

        contributions.append(
            GitHubContribution(
                type="issue",
                repo=repo,
                title=str(raw.get("title", "")).strip(),
                url=str(raw.get("html_url", raw.get("url", ""))).strip(),
                state=str(raw.get("state", "")).strip(),
                created_at=str(raw.get("created_at", "")).strip(),
                closed_at=str(raw.get("closed_at", "") or "").strip(),
                body=str(raw.get("body", "") or "").strip(),
                labels=labels,
            )
        )

    for raw in prs:
        if not isinstance(raw, dict):
            continue
        repo = _extract_repo_from_url(
            str(raw.get("repository_url", raw.get("url", "")))
        )
        labels_raw = raw.get("labels", [])
        labels = []
        if isinstance(labels_raw, list):
            for lbl in labels_raw:
                if isinstance(lbl, dict):
                    labels.append(str(lbl.get("name", "")))
                elif isinstance(lbl, str):
                    labels.append(lbl)

        contributions.append(
            GitHubContribution(
                type="pull_request",
                repo=repo,
                title=str(raw.get("title", "")).strip(),
                url=str(raw.get("html_url", raw.get("url", ""))).strip(),
                state=str(raw.get("state", "")).strip(),
                created_at=str(raw.get("created_at", "")).strip(),
                closed_at=str(
                    raw.get("closed_at", raw.get("merged_at", "")) or ""
                ).strip(),
                body=str(raw.get("body", "") or "").strip(),
                labels=labels,
            )
        )

    return contributions


def _parse_stars(data: dict | list | None) -> list[str]:
    """Parse stars data into a list of repo full_names.

    Handles both ``[{"full_name": "..."}]`` and ``["owner/repo"]`` formats.
    """
    if data is None:
        return []
    if isinstance(data, dict):
        # Some exports wrap in {"stars": [...]}
        data = data.get("stars", data.get("repositories", []))
    if not isinstance(data, list):
        return []

    result: list[str] = []
    for item in data:
        if isinstance(item, str):
            result.append(item.strip())
        elif isinstance(item, dict):
            name = str(item.get("full_name", item.get("repo", ""))).strip()
            if name:
                result.append(name)
    return result


def _extract_repo_from_url(url: str) -> str:
    """Extract ``owner/repo`` from a GitHub API or HTML URL.

    Examples::

        https://api.github.com/repos/octocat/Hello-World → octocat/Hello-World
        https://github.com/octocat/Hello-World/issues/1  → octocat/Hello-World
    """
    if not url:
        return ""
    # API URL pattern: /repos/{owner}/{repo}
    if "/repos/" in url:
        parts = url.split("/repos/", 1)[-1].split("/")
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}"
    # HTML URL pattern: github.com/{owner}/{repo}/...
    if "github.com/" in url:
        parts = url.split("github.com/", 1)[-1].split("/")
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}"
    return ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_github_export(archive_path: Path) -> GitHubProfile:
    """Parse a GitHub data export archive into a typed ``GitHubProfile``.

    Accepts both tar.gz and ZIP formats. Files are located by filename
    pattern rather than fixed path, so nested directory structures are
    handled transparently.

    Missing sections produce empty lists and log warnings rather than
    raising exceptions. ``commits`` is always empty (populated later by
    the git scanner) and ``languages`` on each repo is ``{}`` (enriched
    later by the API client).

    Parameters
    ----------
    archive_path:
        Path to the GitHub data export archive (.tar.gz or .zip).

    Returns
    -------
    GitHubProfile
        Parsed profile with repos, contributions, and starred repos.

    Raises
    ------
    FileNotFoundError
        If *archive_path* does not exist.
    ValueError
        If the file is neither a valid tar.gz nor ZIP archive.
    """
    archive_path = Path(archive_path).expanduser().resolve()
    if not archive_path.exists():
        raise FileNotFoundError(f"GitHub export not found: {archive_path}")

    if tarfile.is_tarfile(str(archive_path)):
        with tarfile.open(str(archive_path), "r:*") as tf:
            return _parse_from_reader(_TarReader(tf))
    elif zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            return _parse_from_reader(_ZipReader(zf))
    else:
        raise ValueError(
            f"Unsupported archive format: {archive_path}. Expected tar.gz or ZIP."
        )


def _parse_from_reader(reader: _ArchiveReader) -> GitHubProfile:
    """Orchestrate parsing from an already-opened archive reader."""
    names = reader.names()

    # --- Profile ---
    profile_raw = _read_json(
        reader,
        names,
        ["user.json", "users.json"],
        label="user profile",
    )
    if profile_raw is None:
        # Try finding user JSON in a users/ directory
        user_files = _find_files_in_dir(names, ["users"])
        if user_files:
            try:
                raw = reader.read(user_files[0])
                profile_raw = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                logger.warning(
                    "GitHub export: failed to parse user file %s: %s",
                    user_files[0],
                    exc,
                )

    if profile_raw is None:
        logger.warning("GitHub export: no user profile found, using empty defaults")
        profile_data = _parse_profile({})
    elif isinstance(profile_raw, list):
        profile_data = _parse_profile(profile_raw[0] if profile_raw else {})
    else:
        profile_data = _parse_profile(profile_raw)

    # --- Repositories ---
    repos_raw = _read_json(
        reader,
        names,
        ["repositories.json", "repos.json"],
        label="repositories",
    )
    repo_list: list[dict] = []
    if isinstance(repos_raw, list):
        repo_list = [r for r in repos_raw if isinstance(r, dict)]
    elif repos_raw is None:
        # Try directory-based repo metadata
        repo_list = _read_json_dir(
            reader, names, ["repositories"], label="repositories dir"
        )
    repos = _parse_repositories(repo_list)

    # --- Issues ---
    issues_raw = _read_json(
        reader,
        names,
        ["issues.json", "issue_events.json"],
        label="issues",
    )
    issues_list: list[dict] = []
    if isinstance(issues_raw, list):
        issues_list = [i for i in issues_raw if isinstance(i, dict)]
    elif issues_raw is None:
        issues_list = _read_json_dir(
            reader, names, ["issues", "issue_events"], label="issues dir"
        )

    # --- Pull requests ---
    prs_raw = _read_json(
        reader,
        names,
        ["pull_requests.json"],
        label="pull requests",
    )
    prs_list: list[dict] = []
    if isinstance(prs_raw, list):
        prs_list = [p for p in prs_raw if isinstance(p, dict)]
    elif prs_raw is None:
        prs_list = _read_json_dir(
            reader, names, ["pull_requests"], label="pull requests dir"
        )

    contributions = _parse_contributions(issues_list, prs_list)

    # --- Stars ---
    stars_raw = _read_json(
        reader,
        names,
        ["stars.json", "starred_repos.json"],
        label="starred repos",
    )
    starred = _parse_stars(stars_raw)

    # --- Organizations (metadata only) ---
    orgs_raw = _read_json(
        reader,
        names,
        ["organizations.json"],
        label="organizations",
    )
    metadata: dict[str, object] = {}
    if orgs_raw is not None:
        metadata["organizations"] = orgs_raw

    return GitHubProfile(
        **profile_data,
        repos=repos,
        commits=[],  # Populated by git scanner (T1.2)
        contributions=contributions,
        pinned_repos=[],  # Not available in export
        starred_repos=starred,
        metadata=metadata,
    )
