"""Frozen dataclasses for GitHub profile data."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GitHubRepo:
    """A GitHub repository with metadata."""

    name: str
    full_name: str
    description: str = ""
    url: str = ""
    language: str = ""
    languages: dict[str, int] = field(default_factory=dict)
    topics: list[str] = field(default_factory=list)
    stars: int = 0
    forks: int = 0
    is_fork: bool = False
    created_at: str = ""
    updated_at: str = ""
    pushed_at: str = ""
    default_branch: str = "main"
    visibility: str = "public"
    license: str = ""
    size_kb: int = 0
    has_local_clone: bool = False
    local_path: str = ""


@dataclass(frozen=True)
class GitHubCommit:
    """A single commit from git log or export data."""

    sha: str
    repo: str
    message: str = ""
    author_date: str = ""
    files_changed: int = 0
    additions: int = 0
    deletions: int = 0
    languages: list[str] = field(default_factory=list)
    source: str = "git_log"


@dataclass(frozen=True)
class GitHubContribution:
    """A pull request, issue, review, or comment."""

    type: str
    repo: str
    title: str = ""
    url: str = ""
    state: str = ""
    created_at: str = ""
    closed_at: str = ""
    body: str = ""
    labels: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TimelineEvent:
    """A single event on the developer timeline visualization."""

    date: str  # ISO date (YYYY-MM-DD)
    type: str  # repo_created, first_commit, language_added, pr_merged, milestone
    title: str
    description: str
    repo: str
    tags: list[str] = field(default_factory=list)
    magnitude: int = 1  # 1-5 for visual sizing


@dataclass(frozen=True)
class GitHubProfile:
    """Aggregated GitHub profile data from export, git log, and API."""

    username: str
    name: str = ""
    bio: str = ""
    company: str = ""
    location: str = ""
    blog: str = ""
    twitter: str = ""
    public_repos: int = 0
    followers: int = 0
    following: int = 0
    created_at: str = ""
    avatar_url: str = ""
    repos: list[GitHubRepo] = field(default_factory=list)
    commits: list[GitHubCommit] = field(default_factory=list)
    contributions: list[GitHubContribution] = field(default_factory=list)
    pinned_repos: list[str] = field(default_factory=list)
    starred_repos: list[str] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Analysis dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LanguageTrend:
    """Language usage tracked over time from commits and repo stats."""

    language: str
    first_seen: str  # ISO date
    last_seen: str  # ISO date
    commit_count: int
    bytes_total: int  # from repo language stats


@dataclass(frozen=True)
class ActivityPeriod:
    """Summary of developer activity within a time window."""

    start: str  # ISO date
    end: str  # ISO date
    repos_active: list[str] = field(default_factory=list)
    commits: int = 0
    prs: int = 0
    issues: int = 0
    primary_languages: list[str] = field(default_factory=list)
    label: str = ""


@dataclass(frozen=True)
class GrowthMilestone:
    """A notable event in the developer's growth trajectory."""

    date: str  # ISO date
    type: str  # first_commit, new_language, first_pr, oss_contribution
    description: str
    repo: str


@dataclass(frozen=True)
class DeveloperAnalysis:
    """Aggregated analysis of a developer's GitHub activity."""

    username: str
    total_commits: int
    total_prs: int
    total_repos: int
    active_since: str  # ISO date
    most_recent: str  # ISO date
    language_trends: list[LanguageTrend] = field(default_factory=list)
    activity_periods: list[ActivityPeriod] = field(default_factory=list)
    milestones: list[GrowthMilestone] = field(default_factory=list)
    top_repos_by_commits: list[tuple[str, int]] = field(default_factory=list)
    primary_languages: list[str] = field(default_factory=list)
    skills_extracted: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TechItem:
    """A technology extracted from GitHub profile data."""

    name: str
    category: str  # language, framework, library, tool, platform
    repos: list[str] = field(default_factory=list)
    bytes_total: int = 0  # from language stats (0 for non-languages)
    first_used: str = ""  # ISO date
    last_used: str = ""
    frequency: int = 0  # number of repos


# ---------------------------------------------------------------------------
# Profile assessment dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProfileSignal:
    """One signal in a GitHub profile readiness assessment."""

    category: str  # bio, repos, activity, readme, social
    name: str
    status: str  # strong, present, weak, missing
    current_value: str
    recommendation: str


@dataclass(frozen=True)
class ProfileAssessment:
    """Overall assessment of a GitHub profile for ML/AI enterprise readiness."""

    username: str
    signals: list[ProfileSignal] = field(default_factory=list)
    overall_score: int = 0  # 0-100
    top_strengths: list[str] = field(default_factory=list)
    critical_gaps: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Profile management dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProfileAction:
    """A recommended action to improve a GitHub profile."""

    action: str  # pin, unpin, star, unstar, follow, unfollow
    target: str  # repo name or username
    reason: str  # why this action is recommended
    priority: str  # high, medium, low


@dataclass(frozen=True)
class ManagePlan:
    """A plan of profile actions generated from an assessment."""

    actions: list[ProfileAction] = field(default_factory=list)
    assessment: ProfileAssessment = field(
        default_factory=lambda: ProfileAssessment(username="")
    )


# ---------------------------------------------------------------------------
# Recommendation dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GitHubRecommendation:
    """One actionable recommendation for improving a GitHub profile."""

    category: str  # signal, visibility, project, community
    priority: str  # high, medium, low
    action: str  # add, remove, contribute, join, update
    title: str  # one-line summary
    description: str  # detailed rationale
    url: str  # link to resource -- empty if N/A
    effort: str  # minimal, moderate, significant


@dataclass(frozen=True)
class RecommendationSet:
    """Aggregated recommendations grouped by category."""

    categories: dict[str, list[GitHubRecommendation]] = field(default_factory=dict)
    generated_at: str = ""
