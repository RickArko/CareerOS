"""Commit analysis and growth trajectory extraction.

Analyses a populated ``GitHubProfile`` to produce language trends,
activity periods, growth milestones, and inferred skills.  All functions
are **pure computation** -- no I/O or API calls.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from .models import (
    ActivityPeriod,
    DeveloperAnalysis,
    GrowthMilestone,
    LanguageTrend,
)

if TYPE_CHECKING:
    from .models import GitHubProfile

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_LANGUAGE_DOMINANCE_THRESHOLD = 0.60
"""Fraction of commits needed for a language to be called "dominant"."""

_OSS_CONTRIBUTION_THRESHOLD = 0.50
"""Fraction of contributions to non-owned repos for an "OSS phase" label."""

_TOPIC_SKILL_MAP: dict[str, str] = {
    "machine-learning": "Machine Learning",
    "ml": "Machine Learning",
    "deep-learning": "Deep Learning",
    "nlp": "Natural Language Processing",
    "computer-vision": "Computer Vision",
    "data-science": "Data Science",
    "devops": "DevOps",
    "ci-cd": "CI/CD",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "terraform": "Terraform",
    "aws": "AWS",
    "gcp": "GCP",
    "azure": "Azure",
    "react": "React",
    "vue": "Vue.js",
    "angular": "Angular",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "graphql": "GraphQL",
    "rest-api": "REST APIs",
    "cli": "CLI Tools",
    "api": "API Development",
    "database": "Databases",
    "postgresql": "PostgreSQL",
    "sqlite": "SQLite",
    "redis": "Redis",
    "testing": "Testing",
    "security": "Security",
    "blockchain": "Blockchain",
}

_DESCRIPTION_SKILL_PATTERNS: list[tuple[str, str]] = [
    (r"\bmachine\s+learning\b", "Machine Learning"),
    (r"\bdeep\s+learning\b", "Deep Learning"),
    (r"\bdata\s+pipeline\b", "Data Pipelines"),
    (r"\betl\b", "ETL"),
    (r"\brest\s*api\b", "REST APIs"),
    (r"\bgraph\s*ql\b", "GraphQL"),
    (r"\bmicroservice", "Microservices"),
    (r"\bci[/ ]cd\b", "CI/CD"),
    (r"\bfull[- ]?stack\b", "Full-Stack Development"),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def analyze_developer(profile: GitHubProfile) -> DeveloperAnalysis:
    """Full analysis pipeline from populated profile data.

    This is the main entry-point.  It delegates to the ``_compute_*`` and
    ``_extract_*`` helpers, then assembles the final ``DeveloperAnalysis``.
    """
    language_trends = _compute_language_trends(profile)
    activity_periods = _compute_activity_periods(profile, period="quarter")
    milestones = _extract_milestones(profile)
    skills = _extract_skills(profile)

    # Aggregate counts
    total_commits = len(profile.commits)
    total_prs = sum(1 for c in profile.contributions if c.type == "pull_request")
    total_repos = len(profile.repos)

    # Date boundaries
    dates = _all_dates(profile)
    active_since = min(dates) if dates else ""
    most_recent = max(dates) if dates else ""

    # Top repos by commit count
    repo_counts: Counter[str] = Counter()
    for commit in profile.commits:
        repo_counts[commit.repo] += 1
    top_repos = repo_counts.most_common(10)

    # Current primary languages (top 5 by total bytes from repos)
    primary_languages = _current_primary_languages(profile)

    return DeveloperAnalysis(
        username=profile.username,
        total_commits=total_commits,
        total_prs=total_prs,
        total_repos=total_repos,
        active_since=active_since,
        most_recent=most_recent,
        language_trends=language_trends,
        activity_periods=activity_periods,
        milestones=milestones,
        top_repos_by_commits=top_repos,
        primary_languages=primary_languages,
        skills_extracted=skills,
    )


# ---------------------------------------------------------------------------
# Language trends
# ---------------------------------------------------------------------------


def _compute_language_trends(
    profile: GitHubProfile,
) -> list[LanguageTrend]:
    """Track language usage over time from commits and repo language stats."""
    # Accumulate first/last seen and commit count from commits
    first_seen: dict[str, str] = {}
    last_seen: dict[str, str] = {}
    commit_count: Counter[str] = Counter()

    for commit in profile.commits:
        date = _iso_date(commit.author_date)
        if not date:
            continue
        for lang in commit.languages:
            lang_lower = lang.lower()
            commit_count[lang_lower] += 1
            if lang_lower not in first_seen or date < first_seen[lang_lower]:
                first_seen[lang_lower] = date
            if lang_lower not in last_seen or date > last_seen[lang_lower]:
                last_seen[lang_lower] = date

    # Accumulate bytes from repo language stats and supplement dates
    bytes_total: Counter[str] = Counter()
    for repo in profile.repos:
        repo_date = _iso_date(repo.created_at)
        for lang, byte_count in repo.languages.items():
            lang_lower = lang.lower()
            bytes_total[lang_lower] += byte_count
            if repo_date:
                if lang_lower not in first_seen or repo_date < first_seen[lang_lower]:
                    first_seen[lang_lower] = repo_date
                if lang_lower not in last_seen or repo_date > last_seen[lang_lower]:
                    last_seen[lang_lower] = repo_date
        # Also consider the primary language for repos without language stats
        if repo.language and not repo.languages:
            lang_lower = repo.language.lower()
            if repo_date:
                if lang_lower not in first_seen or repo_date < first_seen[lang_lower]:
                    first_seen[lang_lower] = repo_date
                if lang_lower not in last_seen or repo_date > last_seen[lang_lower]:
                    last_seen[lang_lower] = repo_date

    # Build trends for all languages seen
    all_languages = set(first_seen) | set(bytes_total)
    trends = [
        LanguageTrend(
            language=lang,
            first_seen=first_seen.get(lang, ""),
            last_seen=last_seen.get(lang, ""),
            commit_count=commit_count.get(lang, 0),
            bytes_total=bytes_total.get(lang, 0),
        )
        for lang in sorted(all_languages)
    ]

    # Sort by commit count descending, then by bytes descending
    trends.sort(key=lambda t: (-t.commit_count, -t.bytes_total))
    return trends


# ---------------------------------------------------------------------------
# Activity periods
# ---------------------------------------------------------------------------


def _compute_activity_periods(
    profile: GitHubProfile,
    period: str = "quarter",
) -> list[ActivityPeriod]:
    """Chunk activity into time periods with summary stats and auto-labels."""
    # Bucket all events into period keys
    buckets: dict[str, _PeriodBucket] = {}

    for commit in profile.commits:
        key = _period_key(commit.author_date, period)
        if not key:
            continue
        bucket = buckets.setdefault(key, _PeriodBucket())
        bucket.repos.add(commit.repo)
        bucket.commits += 1
        for lang in commit.languages:
            bucket.lang_commits[lang.lower()] += 1

    for contrib in profile.contributions:
        key = _period_key(contrib.created_at, period)
        if not key:
            continue
        bucket = buckets.setdefault(key, _PeriodBucket())
        repo_short = contrib.repo.split("/")[-1] if contrib.repo else ""
        if repo_short:
            bucket.repos.add(repo_short)
        if contrib.type == "pull_request":
            bucket.prs += 1
        elif contrib.type == "issue":
            bucket.issues += 1

    if not buckets:
        return []

    # Convert to ActivityPeriod, sorted chronologically
    periods: list[ActivityPeriod] = []
    for key in sorted(buckets):
        bucket = buckets[key]
        start, end = _period_bounds(key, period)
        primary_langs = _top_n_languages(bucket.lang_commits, n=3)

        label = _generate_period_label(bucket, primary_langs, profile.username)

        periods.append(
            ActivityPeriod(
                start=start,
                end=end,
                repos_active=sorted(bucket.repos),
                commits=bucket.commits,
                prs=bucket.prs,
                issues=bucket.issues,
                primary_languages=primary_langs,
                label=label,
            )
        )

    return periods


class _PeriodBucket:
    """Mutable accumulator for a single activity period."""

    __slots__ = ("commits", "issues", "lang_commits", "prs", "repos")

    def __init__(self) -> None:
        self.repos: set[str] = set()
        self.commits: int = 0
        self.prs: int = 0
        self.issues: int = 0
        self.lang_commits: Counter[str] = Counter()


# ---------------------------------------------------------------------------
# Milestones
# ---------------------------------------------------------------------------


def _extract_milestones(
    profile: GitHubProfile,
) -> list[GrowthMilestone]:
    """Identify key career milestones from activity data."""
    milestones: list[GrowthMilestone] = []

    # --- First commit ---
    if profile.commits:
        earliest = min(
            profile.commits,
            key=lambda c: c.author_date if c.author_date else "9999",
        )
        date = _iso_date(earliest.author_date)
        if date:
            milestones.append(
                GrowthMilestone(
                    date=date,
                    type="first_commit",
                    description=(
                        f"First commit in {earliest.repo}: {earliest.message[:80]}"
                    ),
                    repo=earliest.repo,
                )
            )

    # --- New language adoption (from commits) ---
    lang_first: dict[str, tuple[str, str]] = {}  # lang -> (date, repo)
    for commit in sorted(
        profile.commits,
        key=lambda c: c.author_date if c.author_date else "9999",
    ):
        date = _iso_date(commit.author_date)
        if not date:
            continue
        for lang in commit.languages:
            lang_lower = lang.lower()
            if lang_lower not in lang_first:
                lang_first[lang_lower] = (date, commit.repo)

    for lang, (date, repo) in sorted(lang_first.items(), key=lambda kv: kv[1][0]):
        milestones.append(
            GrowthMilestone(
                date=date,
                type="new_language",
                description=f"First use of {lang} in {repo}",
                repo=repo,
            )
        )

    # --- First PR ---
    prs = [c for c in profile.contributions if c.type == "pull_request"]
    if prs:
        earliest_pr = min(
            prs,
            key=lambda c: c.created_at if c.created_at else "9999",
        )
        date = _iso_date(earliest_pr.created_at)
        if date:
            repo_short = earliest_pr.repo.split("/")[-1] if earliest_pr.repo else ""
            milestones.append(
                GrowthMilestone(
                    date=date,
                    type="first_pr",
                    description=(f"First pull request: {earliest_pr.title[:80]}"),
                    repo=repo_short,
                )
            )

    # --- OSS contributions (PRs to non-owned repos) ---
    for contrib in prs:
        if not contrib.repo:
            continue
        owner = contrib.repo.split("/")[0] if "/" in contrib.repo else ""
        if owner and owner != profile.username:
            date = _iso_date(contrib.created_at)
            if date:
                repo_short = contrib.repo.split("/")[-1]
                milestones.append(
                    GrowthMilestone(
                        date=date,
                        type="oss_contribution",
                        description=(
                            f"Contributed to {contrib.repo}: {contrib.title[:60]}"
                        ),
                        repo=repo_short,
                    )
                )

    # Sort chronologically
    milestones.sort(key=lambda m: m.date if m.date else "9999")
    return milestones


# ---------------------------------------------------------------------------
# Skills extraction
# ---------------------------------------------------------------------------


def _extract_skills(profile: GitHubProfile) -> list[str]:
    """Infer skills from repo topics, languages, and descriptions."""
    skills: set[str] = set()

    # From languages (repos + commits)
    for repo in profile.repos:
        if repo.language:
            skills.add(repo.language)
        for lang in repo.languages:
            skills.add(lang)
    for commit in profile.commits:
        for lang in commit.languages:
            skills.add(lang)

    # From repo topics via the skill map
    for repo in profile.repos:
        for topic in repo.topics:
            mapped = _TOPIC_SKILL_MAP.get(topic.lower())
            if mapped:
                skills.add(mapped)

    # From repo descriptions via regex patterns
    for repo in profile.repos:
        desc = repo.description.lower()
        if not desc:
            continue
        for pattern, skill in _DESCRIPTION_SKILL_PATTERNS:
            if re.search(pattern, desc, re.IGNORECASE):
                skills.add(skill)

    return sorted(skills)


# ---------------------------------------------------------------------------
# Helpers (private)
# ---------------------------------------------------------------------------


def _iso_date(timestamp: str) -> str:
    """Extract YYYY-MM-DD from an ISO-8601 timestamp or return ''."""
    if not timestamp:
        return ""
    return timestamp[:10]


def _all_dates(profile: GitHubProfile) -> list[str]:
    """Collect all ISO dates from the profile for boundary detection."""
    dates: list[str] = []
    for commit in profile.commits:
        d = _iso_date(commit.author_date)
        if d:
            dates.append(d)
    for contrib in profile.contributions:
        d = _iso_date(contrib.created_at)
        if d:
            dates.append(d)
    for repo in profile.repos:
        d = _iso_date(repo.created_at)
        if d:
            dates.append(d)
    if profile.created_at:
        d = _iso_date(profile.created_at)
        if d:
            dates.append(d)
    return dates


def _period_key(timestamp: str, period: str) -> str:
    """Map a timestamp to a period key like '2024-Q1' or '2024'."""
    date = _iso_date(timestamp)
    if not date or len(date) < 7:
        return ""
    year = date[:4]
    month = int(date[5:7])
    if period == "quarter":
        quarter = (month - 1) // 3 + 1
        return f"{year}-Q{quarter}"
    return year


def _period_bounds(key: str, period: str) -> tuple[str, str]:
    """Return (start_date, end_date) for a period key."""
    if period == "quarter" and "-Q" in key:
        year, qpart = key.split("-Q")
        quarter = int(qpart)
        start_month = (quarter - 1) * 3 + 1
        end_month = start_month + 2
        # Last day of end month (simplified: use 28 for safety)
        end_day = {
            1: 31,
            2: 28,
            3: 31,
            4: 30,
            5: 31,
            6: 30,
            7: 31,
            8: 31,
            9: 30,
            10: 31,
            11: 30,
            12: 31,
        }.get(end_month, 30)
        return (
            f"{year}-{start_month:02d}-01",
            f"{year}-{end_month:02d}-{end_day:02d}",
        )
    # Year period
    return f"{key}-01-01", f"{key}-12-31"


def _top_n_languages(lang_counts: Counter[str], *, n: int = 3) -> list[str]:
    """Return the top *n* languages by commit count."""
    return [lang for lang, _ in lang_counts.most_common(n)]


def _current_primary_languages(profile: GitHubProfile, *, n: int = 5) -> list[str]:
    """Determine the developer's current top languages by total bytes."""
    byte_counts: Counter[str] = Counter()
    for repo in profile.repos:
        for lang, byte_count in repo.languages.items():
            byte_counts[lang.lower()] += byte_count
        # If no language breakdown, use primary language with size_kb
        if not repo.languages and repo.language:
            byte_counts[repo.language.lower()] += repo.size_kb * 1024

    return [lang for lang, _ in byte_counts.most_common(n)]


def _generate_period_label(
    bucket: _PeriodBucket,
    primary_langs: list[str],
    username: str,
) -> str:
    """Auto-generate a human-readable label for an activity period.

    Rules:
    - Language dominance (>60% commits) -> "{Language} focus"
    - New language appearing -> "Expanding to {Language}"
    - High OSS activity -> "OSS contribution phase"
    - Otherwise -> top language + activity summary
    """
    total_lang_commits = sum(bucket.lang_commits.values())

    # Check for language dominance
    if total_lang_commits > 0 and primary_langs:
        top_lang = primary_langs[0]
        top_count = bucket.lang_commits[top_lang]
        if top_count / total_lang_commits >= _LANGUAGE_DOMINANCE_THRESHOLD:
            return f"{top_lang.title()} focus"

    # Multi-language summary
    if primary_langs:
        lang_label = "/".join(lang.title() for lang in primary_langs[:2])
        if bucket.prs > 0 and bucket.commits > 0:
            return f"{lang_label} development"
        if bucket.commits > 0:
            return f"{lang_label} development"
        if bucket.prs > 0:
            return f"{lang_label} contributions"

    # Contribution-only periods
    if bucket.prs > 0 or bucket.issues > 0:
        return "Community contributions"

    return "Active development"
