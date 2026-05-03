"""Build and render an interactive HTML timeline from GitHub profile data."""

from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader

from careeros.config import owner_dir

from .models import TimelineEvent

if TYPE_CHECKING:
    from .models import GitHubProfile

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "templates"

# ---------------------------------------------------------------------------
# Event type constants
# ---------------------------------------------------------------------------

REPO_CREATED = "repo_created"
FIRST_COMMIT = "first_commit"
LANGUAGE_ADDED = "language_added"
PR_MERGED = "pr_merged"
MILESTONE = "milestone"

_VALID_TYPES = {REPO_CREATED, FIRST_COMMIT, LANGUAGE_ADDED, PR_MERGED, MILESTONE}


# ---------------------------------------------------------------------------
# Build timeline events from profile
# ---------------------------------------------------------------------------


def build_timeline_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Extract and sort chronological events from profile data.

    Scans repos, commits, and contributions to produce a flat list of
    :class:`TimelineEvent` instances sorted by date ascending.
    """
    events: list[TimelineEvent] = []

    events.extend(_repo_events(profile))
    events.extend(_commit_events(profile))
    events.extend(_pr_events(profile))
    events.extend(_language_events(profile))
    events.extend(_milestone_events(profile))

    # Sort by date, then by type for deterministic ordering
    events.sort(key=lambda e: (e.date, e.type, e.title))
    return events


# ---------------------------------------------------------------------------
# Per-type event extractors
# ---------------------------------------------------------------------------


def _repo_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Create repo_created events from profile repos."""
    events: list[TimelineEvent] = []
    for repo in profile.repos:
        date = _normalize_date(repo.created_at)
        if not date:
            continue

        # Magnitude based on stars + fork status
        magnitude = _repo_magnitude(repo.stars, repo.forks)

        tags = list(repo.topics[:5]) if repo.topics else []
        if repo.language and repo.language not in tags:
            tags.insert(0, repo.language)

        events.append(
            TimelineEvent(
                date=date,
                type=REPO_CREATED,
                title=f"Created {repo.name}",
                description=repo.description or "New repository",
                repo=repo.full_name,
                tags=tags,
                magnitude=magnitude,
            )
        )
    return events


def _commit_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Create first_commit events (first commit per repo)."""
    # Group commits by repo, find the earliest per repo
    repo_first: dict[str, tuple[str, str]] = {}  # repo -> (date, message)
    repo_counts: Counter[str] = Counter()

    for commit in profile.commits:
        date = _normalize_date(commit.author_date)
        if not date:
            continue
        repo_counts[commit.repo] += 1
        if commit.repo not in repo_first or date < repo_first[commit.repo][0]:
            repo_first[commit.repo] = (date, commit.message)

    events: list[TimelineEvent] = []
    for repo, (date, message) in repo_first.items():
        count = repo_counts[repo]
        magnitude = _commit_magnitude(count)

        events.append(
            TimelineEvent(
                date=date,
                type=FIRST_COMMIT,
                title=f"First commit in {repo}",
                description=message or "Initial commit",
                repo=repo,
                tags=[f"{count} commits"],
                magnitude=magnitude,
            )
        )
    return events


def _pr_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Create pr_merged events from merged PRs."""
    events: list[TimelineEvent] = []
    for contrib in profile.contributions:
        if contrib.type != "pr" or contrib.state != "merged":
            continue
        date = _normalize_date(contrib.closed_at or contrib.created_at)
        if not date:
            continue

        events.append(
            TimelineEvent(
                date=date,
                type=PR_MERGED,
                title=contrib.title or "Pull request merged",
                description=_truncate(contrib.body, 120) if contrib.body else "Merged",
                repo=contrib.repo,
                tags=list(contrib.labels[:5]),
                magnitude=2,
            )
        )
    return events


def _language_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Create language_added events when a language first appears."""
    # Find earliest date per language across repos
    lang_first: dict[str, tuple[str, str]] = {}  # lang -> (date, repo)

    for repo in profile.repos:
        date = _normalize_date(repo.created_at)
        if not date:
            continue

        languages = list(repo.languages.keys()) if repo.languages else []
        if repo.language and repo.language not in languages:
            languages.append(repo.language)

        for lang in languages:
            if lang not in lang_first or date < lang_first[lang][0]:
                lang_first[lang] = (date, repo.full_name)

    events: list[TimelineEvent] = []
    for lang, (date, repo) in lang_first.items():
        events.append(
            TimelineEvent(
                date=date,
                type=LANGUAGE_ADDED,
                title=f"Started using {lang}",
                description=f"First appeared in {repo}",
                repo=repo,
                tags=[lang],
                magnitude=2,
            )
        )
    return events


def _milestone_events(profile: GitHubProfile) -> list[TimelineEvent]:
    """Create milestone events for notable achievements."""
    events: list[TimelineEvent] = []

    # Account creation
    if profile.created_at:
        date = _normalize_date(profile.created_at)
        if date:
            events.append(
                TimelineEvent(
                    date=date,
                    type=MILESTONE,
                    title="Joined GitHub",
                    description=f"Account created as {profile.username}",
                    repo="",
                    tags=["github"],
                    magnitude=3,
                )
            )

    # Starred repos as milestones (repos with many stars)
    for repo in profile.repos:
        if repo.stars >= 10:
            date = _normalize_date(repo.created_at)
            if date:
                events.append(
                    TimelineEvent(
                        date=date,
                        type=MILESTONE,
                        title=f"{repo.name} reached {repo.stars} stars",
                        description=repo.description or "Popular project",
                        repo=repo.full_name,
                        tags=["popular"],
                        magnitude=min(5, 3 + repo.stars // 50),
                    )
                )

    return events


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_timeline(
    events: list[TimelineEvent],
    username: str,
    output_dir: Path,
) -> Path:
    """Render Jinja2 template to a self-contained HTML file.

    Parameters
    ----------
    events:
        Sorted list of :class:`TimelineEvent` to visualize.
    username:
        GitHub username for the page title.
    output_dir:
        Directory (or file path) where the HTML will be written.
        If *output_dir* ends with ``.html``, it is treated as the
        output file path directly; otherwise ``github-timeline.html``
        is created inside *output_dir*.

    Returns
    -------
    Path
        Absolute path to the written HTML file.
    """
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=True,
    )
    template = env.get_template("timeline.html")
    style_css = (_TEMPLATES_DIR / "timeline.css").read_text(encoding="utf-8")

    # Count events by type
    type_counts: Counter[str] = Counter()
    for ev in events:
        type_counts[ev.type] += 1

    event_counts = {
        "total": len(events),
        "repo_created": type_counts.get(REPO_CREATED, 0),
        "first_commit": type_counts.get(FIRST_COMMIT, 0),
        "pr_merged": type_counts.get(PR_MERGED, 0),
        "language_added": type_counts.get(LANGUAGE_ADDED, 0),
        "milestone": type_counts.get(MILESTONE, 0),
    }

    generated_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    html = template.render(
        username=username,
        events=events,
        event_counts=event_counts,
        style_css=style_css,
        generated_at=generated_at,
    )

    # Resolve output path
    if output_dir.suffix == ".html":
        out_file = output_dir
    else:
        out_file = output_dir / "github-timeline.html"

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(html, encoding="utf-8")

    return out_file.resolve()


# ---------------------------------------------------------------------------
# Load profile from saved snapshot
# ---------------------------------------------------------------------------


def load_profile_from_snapshot(root: Path) -> GitHubProfile | None:
    """Load a GitHubProfile from the export-snapshot.json on disk.

    Returns ``None`` if the snapshot file does not exist.
    """
    from .models import GitHubCommit, GitHubContribution, GitHubProfile, GitHubRepo

    snapshot = owner_dir(root) / "github" / "raw" / "export-snapshot.json"
    if not snapshot.exists():
        return None

    data = json.loads(snapshot.read_text(encoding="utf-8"))

    repos = [
        GitHubRepo(
            name=r.get("name", ""),
            full_name=r.get("full_name", ""),
            description=r.get("description", ""),
            url=r.get("url", ""),
            language=r.get("language", ""),
            languages=r.get("languages", {}),
            topics=r.get("topics", []),
            stars=r.get("stars", 0),
            forks=r.get("forks", 0),
            is_fork=r.get("is_fork", False),
            created_at=r.get("created_at", ""),
            updated_at=r.get("updated_at", ""),
            pushed_at=r.get("pushed_at", ""),
            default_branch=r.get("default_branch", "main"),
            visibility=r.get("visibility", "public"),
            license=r.get("license", ""),
            size_kb=r.get("size_kb", 0),
            has_local_clone=r.get("has_local_clone", False),
            local_path=r.get("local_path", ""),
        )
        for r in data.get("repos", [])
    ]

    commits = [
        GitHubCommit(
            sha=c.get("sha", ""),
            repo=c.get("repo", ""),
            message=c.get("message", ""),
            author_date=c.get("author_date", ""),
            files_changed=c.get("files_changed", 0),
            additions=c.get("additions", 0),
            deletions=c.get("deletions", 0),
            languages=c.get("languages", []),
            source=c.get("source", "git_log"),
        )
        for c in data.get("commits", [])
    ]

    contributions = [
        GitHubContribution(
            type=c.get("type", ""),
            repo=c.get("repo", ""),
            title=c.get("title", ""),
            url=c.get("url", ""),
            state=c.get("state", ""),
            created_at=c.get("created_at", ""),
            closed_at=c.get("closed_at", ""),
            body=c.get("body", ""),
            labels=c.get("labels", []),
        )
        for c in data.get("contributions", [])
    ]

    return GitHubProfile(
        username=data.get("username", ""),
        name=data.get("name", ""),
        bio=data.get("bio", ""),
        company=data.get("company", ""),
        location=data.get("location", ""),
        blog=data.get("blog", ""),
        twitter=data.get("twitter", ""),
        public_repos=data.get("public_repos", 0),
        followers=data.get("followers", 0),
        following=data.get("following", 0),
        created_at=data.get("created_at", ""),
        avatar_url=data.get("avatar_url", ""),
        repos=repos,
        commits=commits,
        contributions=contributions,
        pinned_repos=data.get("pinned_repos", []),
        starred_repos=data.get("starred_repos", []),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_date(raw: str) -> str:
    """Extract YYYY-MM-DD from an ISO datetime string.

    Returns empty string if the input is empty or unparseable.
    """
    if not raw:
        return ""
    # Handle ISO 8601 datetime strings
    try:
        return raw[:10]  # "2024-03-15T..." -> "2024-03-15"
    except (IndexError, TypeError):
        return ""


def _truncate(text: str, max_len: int) -> str:
    """Truncate text to max_len, adding ellipsis if needed."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def _repo_magnitude(stars: int, forks: int) -> int:
    """Compute event magnitude (1-5) from repo metrics."""
    score = stars + forks * 2
    if score >= 100:
        return 5
    if score >= 50:
        return 4
    if score >= 10:
        return 3
    if score >= 1:
        return 2
    return 1


def _commit_magnitude(count: int) -> int:
    """Compute event magnitude (1-5) from commit count."""
    if count >= 500:
        return 5
    if count >= 100:
        return 4
    if count >= 50:
        return 3
    if count >= 10:
        return 2
    return 1
