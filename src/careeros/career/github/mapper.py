"""Map GitHub profile data to CareerOS markdown documents.

Merges data from three sources (export parser, git scanner, optional API
enrichment) into a unified GitHubProfile, then writes markdown files to
the ``db/<owner>/github/`` tree.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from careeros.config import owner_dir

from .client import GitHubAPIError, GitHubClient

if TYPE_CHECKING:
    from .models import GitHubCommit, GitHubContribution, GitHubProfile, GitHubRepo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Slugification (matches linkedin/mapper.py pattern)
# ---------------------------------------------------------------------------


def _slugify(text: str) -> str:
    """Convert text to a filesystem-safe lowercase slug."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ---------------------------------------------------------------------------
# Merge pipeline
# ---------------------------------------------------------------------------


def merge_profile(
    export_profile: GitHubProfile,
    commits: list[GitHubCommit],
    local_repos: dict[str, Path],
) -> GitHubProfile:
    """Merge export data with git log commits and local clone paths.

    Returns a new ``GitHubProfile`` with:

    - ``commits`` populated from git log scan
    - repos updated with ``has_local_clone=True`` and ``local_path``
      where a matching local clone was found
    """
    updated_repos: list[GitHubRepo] = []
    for repo in export_profile.repos:
        local_path = local_repos.get(repo.name)
        if local_path is not None:
            updated_repos.append(
                replace(
                    repo,
                    has_local_clone=True,
                    local_path=str(local_path),
                )
            )
        else:
            updated_repos.append(repo)

    return replace(
        export_profile,
        repos=updated_repos,
        commits=list(commits),
    )


def enrich_repos(
    client: GitHubClient | None,
    repos: list[GitHubRepo],
    etags: dict[str, str],
) -> tuple[list[GitHubRepo], dict[str, str]]:
    """Enrich repos with language stats and topics from the API.

    Gracefully degrades if *client* is ``None`` or the API is unavailable.
    Uses ETags for conditional requests to minimise API calls.

    Returns ``(updated_repos, new_etags)``.
    """
    if client is None or not client.authenticated:
        logger.info("No API client available; skipping enrichment")
        return repos, etags

    new_etags = dict(etags)
    enriched: list[GitHubRepo] = []

    for repo in repos:
        endpoint = f"/repos/{repo.full_name}"
        repo_etag = etags.get(repo.full_name)

        try:
            data, new_etag = client.get(endpoint, etag=repo_etag)
        except GitHubAPIError as exc:
            logger.warning("API enrichment failed for %s: %s", repo.full_name, exc)
            enriched.append(repo)
            continue

        if new_etag:
            new_etags[repo.full_name] = new_etag

        if data is None:
            # 304 Not Modified - data unchanged
            enriched.append(repo)
            continue

        if not isinstance(data, dict):
            enriched.append(repo)
            continue

        # Extract topics
        topics_raw = data.get("topics", repo.topics)
        topics = (
            [str(t) for t in topics_raw]
            if isinstance(topics_raw, list)
            else repo.topics
        )

        # Fetch language breakdown
        languages = dict(repo.languages)
        lang_endpoint = f"/repos/{repo.full_name}/languages"
        lang_etag = etags.get(f"{repo.full_name}/languages")
        try:
            lang_data, lang_new_etag = client.get(lang_endpoint, etag=lang_etag)
            if lang_new_etag:
                new_etags[f"{repo.full_name}/languages"] = lang_new_etag
            if lang_data is not None and isinstance(lang_data, dict):
                languages = {
                    str(k): int(v)
                    for k, v in lang_data.items()
                    if isinstance(v, (int, float))
                }
        except GitHubAPIError as exc:
            logger.warning("Language enrichment failed for %s: %s", repo.full_name, exc)

        enriched.append(
            replace(
                repo,
                topics=topics,
                languages=languages,
            )
        )

    return enriched, new_etags


# ---------------------------------------------------------------------------
# Markdown writers
# ---------------------------------------------------------------------------


def map_profile(
    profile: GitHubProfile,
    root: Path,
    mode: str = "skip",
) -> list[Path]:
    """Write all GitHub data as markdown files under *root*.

    Parameters
    ----------
    profile:
        Merged GitHub profile data.
    root:
        The ``db/`` workspace root.
    mode:
        ``"skip"`` (default) -- do not overwrite existing files.
        ``"overwrite"`` -- always write, even if the file exists.

    Returns
    -------
    list[Path]
        Paths of files actually written.
    """
    root = Path(root).expanduser().resolve()
    written: list[Path] = []

    # Archive raw snapshot first
    raw_path = _write_raw_snapshot(profile, root, mode)
    if raw_path is not None:
        written.append(raw_path)

    result = _write_profile_doc(profile, root, mode)
    if result is not None:
        written.append(result)

    written.extend(_write_repo_docs(profile.repos, root, mode))
    written.extend(_write_contribution_docs(profile.contributions, root, mode))

    commit_path = _write_commit_summary(profile.commits, root, mode)
    if commit_path is not None:
        written.append(commit_path)

    return written


def _write_profile_doc(
    profile: GitHubProfile,
    root: Path,
    mode: str,
) -> Path | None:
    """Write the GitHub profile summary document."""
    if not profile.username:
        return None

    tags = ["github"]
    if profile.location:
        tags.append(_slugify(profile.location))

    lines = [
        "---",
        f"title: {profile.name or profile.username} GitHub Profile",
        "kind: profile",
        "source: github",
        "tags:",
        *[f"  - {t}" for t in tags],
        "---",
        f"# {profile.name or profile.username}",
        "",
    ]
    if profile.bio:
        lines += [f"**{profile.bio}**", ""]
    if profile.company:
        lines += [f"Company: {profile.company}", ""]
    if profile.location:
        lines += [f"Location: {profile.location}", ""]
    if profile.blog:
        lines += [f"Blog: {profile.blog}", ""]

    lines += [
        "## Stats",
        "",
        f"- Public repos: {profile.public_repos}",
        f"- Followers: {profile.followers}",
        f"- Following: {profile.following}",
    ]
    if profile.created_at:
        lines += [f"- Member since: {profile.created_at}"]
    lines.append("")

    if profile.repos:
        lines += ["## Repositories", ""]
        for repo in profile.repos:
            desc = f" - {repo.description}" if repo.description else ""
            lines.append(f"- [{repo.name}]({repo.url}){desc}")
        lines.append("")

    path = owner_dir(root) / "github" / "profile.md"
    return _write_file(path, "\n".join(lines), mode)


def _write_repo_docs(
    repos: list[GitHubRepo],
    root: Path,
    mode: str,
) -> list[Path]:
    """Write per-repo markdown documents."""
    written: list[Path] = []
    repo_dir = owner_dir(root) / "github" / "repos"

    for repo in repos:
        slug = _slugify(repo.name)
        if not slug:
            continue

        tags = ["github"]
        if repo.language:
            tags.append(_slugify(repo.language))
        tags.extend(_slugify(t) for t in repo.topics if _slugify(t))

        # Deduplicate tags while preserving order
        seen: set[str] = set()
        unique_tags: list[str] = []
        for t in tags:
            if t not in seen:
                seen.add(t)
                unique_tags.append(t)

        title = f"{repo.name} - {repo.description}" if repo.description else repo.name

        lines = [
            "---",
            f'title: "{title}"',
            "kind: project",
            "source: github",
            "tags:",
            *[f"  - {t}" for t in unique_tags],
        ]
        if repo.url:
            lines.append(f"github_url: {repo.url}")
        if repo.stars:
            lines.append(f"github_stars: {repo.stars}")
        if repo.language:
            lines.append(f"github_language: {repo.language}")
        lines += ["---", f"# {repo.name}", ""]

        if repo.description:
            lines += [repo.description, ""]
        if repo.url:
            lines += [f"URL: {repo.url}", ""]

        # Details section
        details: list[str] = []
        if repo.language:
            details.append(f"- Primary language: {repo.language}")
        if repo.languages:
            lang_parts = ", ".join(
                f"{lang} ({pct})"
                for lang, pct in sorted(
                    repo.languages.items(), key=lambda x: x[1], reverse=True
                )
            )
            details.append(f"- Languages: {lang_parts}")
        if repo.stars:
            details.append(f"- Stars: {repo.stars}")
        if repo.forks:
            details.append(f"- Forks: {repo.forks}")
        if repo.license:
            details.append(f"- License: {repo.license}")
        if repo.visibility:
            details.append(f"- Visibility: {repo.visibility}")
        if repo.created_at:
            details.append(f"- Created: {repo.created_at}")
        if repo.updated_at:
            details.append(f"- Updated: {repo.updated_at}")
        if repo.is_fork:
            details.append("- Fork: yes")
        if repo.has_local_clone:
            details.append(f"- Local clone: {repo.local_path}")

        if details:
            lines += ["## Details", "", *details, ""]

        if repo.topics:
            lines += [
                "## Topics",
                "",
                ", ".join(repo.topics),
                "",
            ]

        path = repo_dir / f"{slug}.md"
        result = _write_file(path, "\n".join(lines), mode)
        if result is not None:
            written.append(result)

    return written


def _extract_number(url: str) -> str:
    """Extract issue/PR number from a GitHub URL.

    Examples::

        https://github.com/user/repo/issues/42 -> "42"
        https://github.com/user/repo/pull/7    -> "7"
    """
    if not url:
        return "0"
    parts = url.rstrip("/").split("/")
    if parts and parts[-1].isdigit():
        return parts[-1]
    return "0"


def _write_contribution_docs(
    contributions: list[GitHubContribution],
    root: Path,
    mode: str,
) -> list[Path]:
    """Write per-contribution markdown documents."""
    written: list[Path] = []
    contrib_dir = owner_dir(root) / "github" / "contributions"

    # Track slugs to avoid collisions
    seen_slugs: set[str] = set()

    for contrib in contributions:
        repo_slug = _slugify(contrib.repo.split("/")[-1]) if contrib.repo else "unknown"
        number = _extract_number(contrib.url)
        type_slug = _slugify(contrib.type)
        slug = f"{type_slug}-{repo_slug}-{number}"

        # Handle slug collisions
        if slug in seen_slugs:
            counter = 2
            while f"{slug}-{counter}" in seen_slugs:
                counter += 1
            slug = f"{slug}-{counter}"
        seen_slugs.add(slug)

        kind_map: dict[str, str] = {
            "pull_request": "accomplishment",
            "issue": "story",
        }
        kind = kind_map.get(contrib.type, "story")

        tags = ["github", type_slug]
        tags.extend(_slugify(lbl) for lbl in contrib.labels if _slugify(lbl))

        lines = [
            "---",
            f'title: "{contrib.title}"',
            f"kind: {kind}",
            "source: github",
        ]
        if contrib.repo:
            lines.append(f"company: {contrib.repo}")
        lines += [
            "tags:",
            *[f"  - {t}" for t in tags],
            "---",
            f"# {contrib.title}",
            "",
        ]
        if contrib.url:
            lines += [f"URL: {contrib.url}", ""]
        if contrib.repo:
            lines += [f"Repository: {contrib.repo}", ""]
        if contrib.state:
            lines += [f"State: {contrib.state}", ""]
        if contrib.created_at:
            lines += [f"Created: {contrib.created_at}", ""]
        if contrib.closed_at:
            lines += [f"Closed: {contrib.closed_at}", ""]
        if contrib.body:
            lines += ["## Description", "", contrib.body, ""]
        if contrib.labels:
            lines += [f"Labels: {', '.join(contrib.labels)}", ""]

        path = contrib_dir / f"{slug}.md"
        result = _write_file(path, "\n".join(lines), mode)
        if result is not None:
            written.append(result)

    return written


def _write_commit_summary(
    commits: list[GitHubCommit],
    root: Path,
    mode: str,
) -> Path | None:
    """Write an aggregated commit summary document."""
    if not commits:
        return None

    # Aggregate stats
    total_additions = sum(c.additions for c in commits)
    total_deletions = sum(c.deletions for c in commits)
    total_files = sum(c.files_changed for c in commits)

    repo_counts: Counter[str] = Counter()
    lang_counts: Counter[str] = Counter()
    for commit in commits:
        repo_counts[commit.repo] += 1
        for lang in commit.languages:
            lang_counts[lang] += 1

    # All unique languages as tags
    tags = ["github", "commits"]
    for lang in sorted(lang_counts.keys()):
        slug = _slugify(lang)
        if slug and slug not in tags:
            tags.append(slug)

    lines = [
        "---",
        "title: GitHub Commit History",
        "kind: accomplishment",
        "source: github",
        "tags:",
        *[f"  - {t}" for t in tags],
        "---",
        "# GitHub Commit History",
        "",
        "## Summary",
        "",
        f"- Total commits: {len(commits)}",
        f"- Total files changed: {total_files}",
        f"- Total additions: {total_additions}",
        f"- Total deletions: {total_deletions}",
        f"- Repositories: {len(repo_counts)}",
        "",
    ]

    # Per-repo breakdown
    lines += ["## Repositories", ""]
    for repo, count in repo_counts.most_common():
        lines.append(f"- {repo}: {count} commits")
    lines.append("")

    # Language breakdown
    if lang_counts:
        lines += ["## Languages", ""]
        for lang, count in lang_counts.most_common():
            lines.append(f"- {lang}: {count} commits")
        lines.append("")

    # Recent commits (last 20)
    lines += ["## Recent Commits", ""]
    sorted_commits = sorted(commits, key=lambda c: c.author_date, reverse=True)
    for commit in sorted_commits[:20]:
        date_part = commit.author_date[:10] if commit.author_date else "?"
        lines.append(f"- [{date_part}] {commit.repo}: {commit.message}")
    lines.append("")

    path = owner_dir(root) / "github" / "commit-log.md"
    return _write_file(path, "\n".join(lines), mode)


def _write_raw_snapshot(
    profile: GitHubProfile,
    root: Path,
    mode: str,
) -> Path | None:
    """Serialize the merged profile to JSON for re-processing."""
    path = owner_dir(root) / "github" / "raw" / "export-snapshot.json"

    if mode == "skip" and path.exists():
        return None

    data = _profile_to_dict(profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return path


def _profile_to_dict(profile: GitHubProfile) -> dict[str, Any]:
    """Convert a GitHubProfile to a JSON-serializable dict."""
    return {
        "username": profile.username,
        "name": profile.name,
        "bio": profile.bio,
        "company": profile.company,
        "location": profile.location,
        "blog": profile.blog,
        "twitter": profile.twitter,
        "public_repos": profile.public_repos,
        "followers": profile.followers,
        "following": profile.following,
        "created_at": profile.created_at,
        "avatar_url": profile.avatar_url,
        "repos": [
            {
                "name": r.name,
                "full_name": r.full_name,
                "description": r.description,
                "url": r.url,
                "language": r.language,
                "languages": r.languages,
                "topics": r.topics,
                "stars": r.stars,
                "forks": r.forks,
                "is_fork": r.is_fork,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
                "pushed_at": r.pushed_at,
                "default_branch": r.default_branch,
                "visibility": r.visibility,
                "license": r.license,
                "size_kb": r.size_kb,
                "has_local_clone": r.has_local_clone,
                "local_path": r.local_path,
            }
            for r in profile.repos
        ],
        "commits": [
            {
                "sha": c.sha,
                "repo": c.repo,
                "message": c.message,
                "author_date": c.author_date,
                "files_changed": c.files_changed,
                "additions": c.additions,
                "deletions": c.deletions,
                "languages": c.languages,
                "source": c.source,
            }
            for c in profile.commits
        ],
        "contributions": [
            {
                "type": c.type,
                "repo": c.repo,
                "title": c.title,
                "url": c.url,
                "state": c.state,
                "created_at": c.created_at,
                "closed_at": c.closed_at,
                "body": c.body,
                "labels": c.labels,
            }
            for c in profile.contributions
        ],
        "pinned_repos": profile.pinned_repos,
        "starred_repos": profile.starred_repos,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_file(path: Path, content: str, mode: str) -> Path | None:
    """Write content to *path* respecting the import mode."""
    if mode == "skip" and path.exists():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
