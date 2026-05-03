"""Tests for the GitHub commit analyzer and growth trajectory."""

from __future__ import annotations

from careeros.career.github.analyzer import (
    _compute_activity_periods,
    _compute_language_trends,
    _extract_milestones,
    _extract_skills,
    analyze_developer,
)
from careeros.career.github.models import (
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
)

# ---------------------------------------------------------------------------
# Synthetic test data
# ---------------------------------------------------------------------------

_REPO_PYTHON = GitHubRepo(
    name="career-os",
    full_name="testuser/career-os",
    description="Local-first career knowledge base with machine learning",
    url="https://github.com/testuser/career-os",
    language="Python",
    languages={"Python": 80000, "Shell": 5000},
    topics=["career", "python", "cli", "sqlite"],
    stars=15,
    forks=3,
    created_at="2024-01-10T00:00:00Z",
    updated_at="2024-06-01T00:00:00Z",
    visibility="public",
    size_kb=2048,
)

_REPO_TS = GitHubRepo(
    name="web-dashboard",
    full_name="testuser/web-dashboard",
    description="Full-stack TypeScript dashboard",
    url="https://github.com/testuser/web-dashboard",
    language="TypeScript",
    languages={"TypeScript": 60000, "CSS": 10000},
    topics=["react", "typescript", "dashboard"],
    stars=5,
    created_at="2024-04-01T00:00:00Z",
    updated_at="2024-07-01T00:00:00Z",
    visibility="public",
    size_kb=1024,
)

_REPO_NO_LANG_STATS = GitHubRepo(
    name="notes",
    full_name="testuser/notes",
    description="Personal notes",
    language="Markdown",
    created_at="2023-06-15T00:00:00Z",
    size_kb=50,
)

_COMMITS = [
    GitHubCommit(
        sha="aaa111",
        repo="career-os",
        message="feat: initial scaffold",
        author_date="2024-01-15T10:00:00Z",
        files_changed=10,
        additions=500,
        deletions=0,
        languages=["Python"],
    ),
    GitHubCommit(
        sha="aaa222",
        repo="career-os",
        message="feat: add FTS5 search",
        author_date="2024-02-20T10:00:00Z",
        files_changed=5,
        additions=200,
        deletions=50,
        languages=["Python"],
    ),
    GitHubCommit(
        sha="aaa333",
        repo="career-os",
        message="fix: handle empty input",
        author_date="2024-03-10T09:00:00Z",
        files_changed=2,
        additions=10,
        deletions=3,
        languages=["Python"],
    ),
    GitHubCommit(
        sha="bbb111",
        repo="web-dashboard",
        message="feat: dashboard layout",
        author_date="2024-04-05T14:00:00Z",
        files_changed=8,
        additions=300,
        deletions=20,
        languages=["TypeScript"],
    ),
    GitHubCommit(
        sha="bbb222",
        repo="web-dashboard",
        message="feat: add charts",
        author_date="2024-05-15T11:00:00Z",
        files_changed=4,
        additions=150,
        deletions=10,
        languages=["TypeScript", "CSS"],
    ),
    GitHubCommit(
        sha="aaa444",
        repo="career-os",
        message="feat: briefing engine",
        author_date="2024-06-01T10:00:00Z",
        files_changed=6,
        additions=350,
        deletions=20,
        languages=["Python"],
    ),
]

_CONTRIB_PR_OWN = GitHubContribution(
    type="pull_request",
    repo="testuser/career-os",
    title="Implement briefing engine",
    url="https://github.com/testuser/career-os/pull/5",
    state="merged",
    created_at="2024-03-01T00:00:00Z",
    closed_at="2024-03-05T00:00:00Z",
    body="Adds relevance scoring.",
    labels=["feature"],
)

_CONTRIB_PR_OSS = GitHubContribution(
    type="pull_request",
    repo="opensource/cool-lib",
    title="Fix typo in README",
    url="https://github.com/opensource/cool-lib/pull/42",
    state="merged",
    created_at="2024-05-20T00:00:00Z",
    closed_at="2024-05-21T00:00:00Z",
    body="Small fix.",
    labels=["docs"],
)

_CONTRIB_ISSUE = GitHubContribution(
    type="issue",
    repo="testuser/career-os",
    title="Add FTS5 support",
    url="https://github.com/testuser/career-os/issues/1",
    state="closed",
    created_at="2024-02-01T00:00:00Z",
    closed_at="2024-02-15T00:00:00Z",
    body="We need full-text search.",
    labels=["enhancement"],
)

_PROFILE = GitHubProfile(
    username="testuser",
    name="Test User",
    bio="Python developer",
    company="TestCo",
    created_at="2015-03-15T00:00:00Z",
    public_repos=3,
    repos=[_REPO_PYTHON, _REPO_TS, _REPO_NO_LANG_STATS],
    commits=list(_COMMITS),
    contributions=[_CONTRIB_PR_OWN, _CONTRIB_PR_OSS, _CONTRIB_ISSUE],
)


# ---------------------------------------------------------------------------
# Tests — analyze_developer (integration)
# ---------------------------------------------------------------------------


class TestAnalyzeDeveloper:
    def test_returns_populated_analysis(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert analysis.username == "testuser"
        assert analysis.total_commits == 6
        assert analysis.total_prs == 2
        assert analysis.total_repos == 3

    def test_date_boundaries(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert analysis.active_since <= "2015-03-15"
        assert analysis.most_recent >= "2024-06-01"

    def test_has_language_trends(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.language_trends) > 0
        langs = {t.language for t in analysis.language_trends}
        assert "python" in langs
        assert "typescript" in langs

    def test_has_activity_periods(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.activity_periods) > 0

    def test_has_milestones(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.milestones) > 0
        types = {m.type for m in analysis.milestones}
        assert "first_commit" in types

    def test_has_top_repos(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.top_repos_by_commits) > 0
        repo_names = [r for r, _ in analysis.top_repos_by_commits]
        assert "career-os" in repo_names

    def test_has_primary_languages(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.primary_languages) > 0

    def test_has_skills(self) -> None:
        analysis = analyze_developer(_PROFILE)
        assert len(analysis.skills_extracted) > 0


# ---------------------------------------------------------------------------
# Tests — language trends
# ---------------------------------------------------------------------------


class TestLanguageTrends:
    def test_tracks_first_and_last_seen(self) -> None:
        trends = _compute_language_trends(_PROFILE)
        python_trend = next(t for t in trends if t.language == "python")
        assert python_trend.first_seen <= "2024-01-15"
        assert python_trend.last_seen >= "2024-06-01"

    def test_counts_commits_per_language(self) -> None:
        trends = _compute_language_trends(_PROFILE)
        python_trend = next(t for t in trends if t.language == "python")
        assert python_trend.commit_count == 4  # 4 Python commits

        ts_trend = next(t for t in trends if t.language == "typescript")
        assert ts_trend.commit_count == 2  # 2 TypeScript commits

    def test_includes_bytes_from_repos(self) -> None:
        trends = _compute_language_trends(_PROFILE)
        python_trend = next(t for t in trends if t.language == "python")
        assert python_trend.bytes_total == 80000

    def test_sorted_by_commit_count(self) -> None:
        trends = _compute_language_trends(_PROFILE)
        counts = [t.commit_count for t in trends]
        assert counts == sorted(counts, reverse=True)

    def test_includes_repo_only_languages(self) -> None:
        """Languages from repo stats without commits still appear."""
        trends = _compute_language_trends(_PROFILE)
        langs = {t.language for t in trends}
        assert "shell" in langs  # from career-os languages dict
        assert "css" in langs  # from web-dashboard languages dict

    def test_repo_without_lang_stats(self) -> None:
        """Primary language with no languages dict uses created_at."""
        trends = _compute_language_trends(_PROFILE)
        langs = {t.language for t in trends}
        assert "markdown" in langs

    def test_empty_commits(self) -> None:
        profile = GitHubProfile(username="empty")
        trends = _compute_language_trends(profile)
        assert trends == []


# ---------------------------------------------------------------------------
# Tests — activity periods
# ---------------------------------------------------------------------------


class TestActivityPeriods:
    def test_chunks_by_quarter(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        assert len(periods) >= 2
        # Q1 2024 should have Python commits
        q1 = next((p for p in periods if p.start == "2024-01-01"), None)
        assert q1 is not None
        assert q1.commits > 0

    def test_period_has_repos(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        q1 = next(p for p in periods if p.start == "2024-01-01")
        assert "career-os" in q1.repos_active

    def test_period_counts_prs_and_issues(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        # Q1 2024 has the PR and the issue
        q1 = next(p for p in periods if p.start == "2024-01-01")
        assert q1.prs >= 1 or q1.issues >= 1

    def test_period_has_languages(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        q1 = next(p for p in periods if p.start == "2024-01-01")
        assert "python" in q1.primary_languages

    def test_period_has_label(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        for period in periods:
            assert period.label != ""

    def test_dominant_language_label(self) -> None:
        """When >60% commits are one language, label reflects that."""
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        q1 = next(p for p in periods if p.start == "2024-01-01")
        # Q1 is all Python commits
        assert "python" in q1.label.lower()

    def test_sorted_chronologically(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="quarter")
        starts = [p.start for p in periods]
        assert starts == sorted(starts)

    def test_year_period(self) -> None:
        periods = _compute_activity_periods(_PROFILE, period="year")
        assert len(periods) >= 1
        assert periods[0].start.endswith("-01-01")
        assert periods[0].end.endswith("-12-31")

    def test_empty_profile(self) -> None:
        profile = GitHubProfile(username="empty")
        periods = _compute_activity_periods(profile)
        assert periods == []


# ---------------------------------------------------------------------------
# Tests — milestones
# ---------------------------------------------------------------------------


class TestMilestones:
    def test_includes_first_commit(self) -> None:
        milestones = _extract_milestones(_PROFILE)
        first_commits = [m for m in milestones if m.type == "first_commit"]
        assert len(first_commits) == 1
        assert first_commits[0].date == "2024-01-15"
        assert first_commits[0].repo == "career-os"

    def test_includes_new_languages(self) -> None:
        milestones = _extract_milestones(_PROFILE)
        new_langs = [m for m in milestones if m.type == "new_language"]
        lang_names = {
            m.description.split("First use of ")[1].split(" in ")[0] for m in new_langs
        }
        assert "python" in lang_names
        assert "typescript" in lang_names

    def test_includes_first_pr(self) -> None:
        milestones = _extract_milestones(_PROFILE)
        first_prs = [m for m in milestones if m.type == "first_pr"]
        assert len(first_prs) == 1
        assert first_prs[0].date == "2024-03-01"

    def test_includes_oss_contribution(self) -> None:
        milestones = _extract_milestones(_PROFILE)
        oss = [m for m in milestones if m.type == "oss_contribution"]
        assert len(oss) == 1
        assert "cool-lib" in oss[0].repo

    def test_sorted_chronologically(self) -> None:
        milestones = _extract_milestones(_PROFILE)
        dates = [m.date for m in milestones]
        assert dates == sorted(dates)

    def test_empty_commits(self) -> None:
        profile = GitHubProfile(username="empty")
        milestones = _extract_milestones(profile)
        assert milestones == []

    def test_no_prs(self) -> None:
        profile = GitHubProfile(
            username="testuser",
            commits=_COMMITS[:1],
        )
        milestones = _extract_milestones(profile)
        types = {m.type for m in milestones}
        assert "first_commit" in types
        assert "first_pr" not in types


# ---------------------------------------------------------------------------
# Tests — skills extraction
# ---------------------------------------------------------------------------


class TestSkillsExtraction:
    def test_extracts_languages(self) -> None:
        skills = _extract_skills(_PROFILE)
        # Languages from repos and commits
        skills_lower = {s.lower() for s in skills}
        assert "python" in skills_lower
        assert "typescript" in skills_lower

    def test_extracts_from_topics(self) -> None:
        skills = _extract_skills(_PROFILE)
        # "react" topic maps to "React"
        assert "React" in skills

    def test_extracts_from_descriptions(self) -> None:
        skills = _extract_skills(_PROFILE)
        # "machine learning" in career-os description
        assert "Machine Learning" in skills

    def test_extracts_fullstack_from_description(self) -> None:
        skills = _extract_skills(_PROFILE)
        # "Full-stack" in web-dashboard description
        assert "Full-Stack Development" in skills

    def test_extracts_sqlite_from_topics(self) -> None:
        skills = _extract_skills(_PROFILE)
        assert "SQLite" in skills

    def test_returns_sorted(self) -> None:
        skills = _extract_skills(_PROFILE)
        assert skills == sorted(skills)

    def test_empty_profile(self) -> None:
        profile = GitHubProfile(username="empty")
        skills = _extract_skills(profile)
        assert skills == []


# ---------------------------------------------------------------------------
# Tests — edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_single_repo_no_commits(self) -> None:
        profile = GitHubProfile(
            username="single",
            repos=[_REPO_PYTHON],
        )
        analysis = analyze_developer(profile)
        assert analysis.total_commits == 0
        assert analysis.total_repos == 1
        assert len(analysis.language_trends) > 0

    def test_commits_without_repos(self) -> None:
        profile = GitHubProfile(
            username="committer",
            commits=_COMMITS[:2],
        )
        analysis = analyze_developer(profile)
        assert analysis.total_commits == 2
        assert analysis.total_repos == 0

    def test_commits_without_languages(self) -> None:
        bare_commit = GitHubCommit(
            sha="bare",
            repo="bare-repo",
            message="empty langs",
            author_date="2024-01-01T00:00:00Z",
        )
        profile = GitHubProfile(
            username="bare",
            commits=[bare_commit],
        )
        analysis = analyze_developer(profile)
        assert analysis.total_commits == 1
        # Still produces valid output
        assert analysis.active_since == "2024-01-01"

    def test_contributions_only(self) -> None:
        profile = GitHubProfile(
            username="contributor",
            contributions=[_CONTRIB_ISSUE],
        )
        analysis = analyze_developer(profile)
        assert analysis.total_prs == 0
        assert len(analysis.activity_periods) > 0

    def test_completely_empty_profile(self) -> None:
        profile = GitHubProfile(username="ghost")
        analysis = analyze_developer(profile)
        assert analysis.total_commits == 0
        assert analysis.total_prs == 0
        assert analysis.total_repos == 0
        assert analysis.active_since == ""
        assert analysis.most_recent == ""
        assert analysis.language_trends == []
        assert analysis.activity_periods == []
        assert analysis.milestones == []
        assert analysis.skills_extracted == []

    def test_commit_without_date(self) -> None:
        """Commits missing author_date should not crash analysis."""
        dateless = GitHubCommit(
            sha="nodate",
            repo="some-repo",
            message="no date",
            languages=["Python"],
        )
        profile = GitHubProfile(
            username="dateless",
            commits=[dateless],
        )
        analysis = analyze_developer(profile)
        # Should still complete without error
        assert analysis.total_commits == 1

    def test_pure_computation_no_io(self) -> None:
        """Verify analyze_developer needs no filesystem or network."""
        # This test simply ensures the function runs with only in-memory data
        analysis = analyze_developer(_PROFILE)
        assert isinstance(analysis.username, str)
        assert isinstance(analysis.language_trends, list)
        assert isinstance(analysis.activity_periods, list)
        assert isinstance(analysis.milestones, list)
