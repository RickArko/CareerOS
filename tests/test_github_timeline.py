"""Tests for GitHub timeline visualization."""

from __future__ import annotations

from pathlib import Path

from careeros.career.github.models import (
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
    TimelineEvent,
)
from careeros.career.github.timeline import (
    FIRST_COMMIT,
    LANGUAGE_ADDED,
    MILESTONE,
    PR_MERGED,
    REPO_CREATED,
    build_timeline_events,
    render_timeline,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_profile(
    repos: list[GitHubRepo] | None = None,
    commits: list[GitHubCommit] | None = None,
    contributions: list[GitHubContribution] | None = None,
    created_at: str = "2020-01-15T00:00:00Z",
) -> GitHubProfile:
    return GitHubProfile(
        username="testdev",
        name="Test Developer",
        created_at=created_at,
        repos=repos or [],
        commits=commits or [],
        contributions=contributions or [],
    )


def _make_repo(
    name: str = "my-repo",
    created_at: str = "2023-06-01T00:00:00Z",
    language: str = "Python",
    languages: dict[str, int] | None = None,
    stars: int = 0,
    forks: int = 0,
    topics: list[str] | None = None,
    description: str = "A test repo",
) -> GitHubRepo:
    return GitHubRepo(
        name=name,
        full_name=f"testdev/{name}",
        created_at=created_at,
        language=language,
        languages=languages or {},
        stars=stars,
        forks=forks,
        topics=topics or [],
        description=description,
    )


# ---------------------------------------------------------------------------
# TimelineEvent model tests
# ---------------------------------------------------------------------------


class TestTimelineEvent:
    def test_construction(self) -> None:
        event = TimelineEvent(
            date="2024-01-15",
            type="repo_created",
            title="Created my-repo",
            description="A new project",
            repo="user/my-repo",
            tags=["python", "ml"],
            magnitude=3,
        )
        assert event.date == "2024-01-15"
        assert event.type == "repo_created"
        assert event.magnitude == 3
        assert "python" in event.tags

    def test_defaults(self) -> None:
        event = TimelineEvent(
            date="2024-01-01",
            type="milestone",
            title="Test",
            description="Desc",
            repo="r",
        )
        assert event.tags == []
        assert event.magnitude == 1

    def test_frozen(self) -> None:
        event = TimelineEvent(
            date="2024-01-01",
            type="milestone",
            title="T",
            description="D",
            repo="r",
        )
        try:
            event.date = "2025-01-01"  # type: ignore[misc]
            raise AssertionError("Should have raised FrozenInstanceError")
        except AttributeError:
            pass


# ---------------------------------------------------------------------------
# build_timeline_events tests
# ---------------------------------------------------------------------------


class TestBuildTimelineEvents:
    def test_empty_profile(self) -> None:
        profile = _make_profile(created_at="")
        events = build_timeline_events(profile)
        assert events == []

    def test_repo_created_events(self) -> None:
        repos = [
            _make_repo("alpha", created_at="2023-03-01T00:00:00Z"),
            _make_repo("beta", created_at="2023-06-15T00:00:00Z"),
        ]
        profile = _make_profile(repos=repos, created_at="")
        events = build_timeline_events(profile)

        repo_events = [e for e in events if e.type == REPO_CREATED]
        assert len(repo_events) == 2
        assert repo_events[0].date <= repo_events[1].date

    def test_first_commit_events(self) -> None:
        commits = [
            GitHubCommit(
                sha="aaa",
                repo="my-repo",
                message="initial",
                author_date="2023-06-05T10:00:00Z",
            ),
            GitHubCommit(
                sha="bbb",
                repo="my-repo",
                message="update",
                author_date="2023-06-10T10:00:00Z",
            ),
            GitHubCommit(
                sha="ccc",
                repo="other-repo",
                message="start",
                author_date="2023-07-01T10:00:00Z",
            ),
        ]
        profile = _make_profile(commits=commits, created_at="")
        events = build_timeline_events(profile)

        commit_events = [e for e in events if e.type == FIRST_COMMIT]
        assert len(commit_events) == 2
        # First commit per repo
        my_repo_ev = next(e for e in commit_events if e.repo == "my-repo")
        assert my_repo_ev.date == "2023-06-05"
        assert "2 commits" in my_repo_ev.tags

    def test_pr_merged_events(self) -> None:
        contributions = [
            GitHubContribution(
                type="pr",
                repo="org/repo",
                title="Fix bug",
                state="merged",
                created_at="2024-01-10T00:00:00Z",
                closed_at="2024-01-12T00:00:00Z",
                labels=["bugfix"],
            ),
            GitHubContribution(
                type="pr",
                repo="org/repo",
                title="Open PR",
                state="open",
                created_at="2024-02-01T00:00:00Z",
            ),
            GitHubContribution(
                type="issue",
                repo="org/repo",
                title="An issue",
                state="closed",
                created_at="2024-01-15T00:00:00Z",
            ),
        ]
        profile = _make_profile(contributions=contributions, created_at="")
        events = build_timeline_events(profile)

        pr_events = [e for e in events if e.type == PR_MERGED]
        assert len(pr_events) == 1
        assert pr_events[0].title == "Fix bug"
        assert pr_events[0].date == "2024-01-12"

    def test_language_added_events(self) -> None:
        repos = [
            _make_repo(
                "repo-a",
                created_at="2022-01-01T00:00:00Z",
                language="Python",
                languages={"Python": 5000, "SQL": 1000},
            ),
            _make_repo(
                "repo-b",
                created_at="2023-01-01T00:00:00Z",
                language="Rust",
                languages={"Rust": 3000},
            ),
        ]
        profile = _make_profile(repos=repos, created_at="")
        events = build_timeline_events(profile)

        lang_events = [e for e in events if e.type == LANGUAGE_ADDED]
        lang_names = {e.tags[0] for e in lang_events if e.tags}
        assert "Python" in lang_names
        assert "SQL" in lang_names
        assert "Rust" in lang_names

    def test_milestone_github_joined(self) -> None:
        profile = _make_profile(created_at="2018-05-20T00:00:00Z")
        events = build_timeline_events(profile)

        milestones = [e for e in events if e.type == MILESTONE]
        joined = [e for e in milestones if "Joined" in e.title]
        assert len(joined) == 1
        assert joined[0].date == "2018-05-20"

    def test_milestone_popular_repo(self) -> None:
        repos = [
            _make_repo("popular", stars=25, created_at="2023-01-01T00:00:00Z"),
        ]
        profile = _make_profile(repos=repos, created_at="")
        events = build_timeline_events(profile)

        milestones = [e for e in events if e.type == MILESTONE and "stars" in e.title]
        assert len(milestones) == 1
        assert "25 stars" in milestones[0].title

    def test_events_sorted_by_date(self) -> None:
        repos = [
            _make_repo("late", created_at="2024-06-01T00:00:00Z"),
            _make_repo("early", created_at="2022-01-01T00:00:00Z"),
        ]
        profile = _make_profile(repos=repos, created_at="2020-01-01T00:00:00Z")
        events = build_timeline_events(profile)

        dates = [e.date for e in events]
        assert dates == sorted(dates)

    def test_correct_magnitudes(self) -> None:
        repos = [
            _make_repo("small", stars=0, forks=0),
            _make_repo("medium", stars=15, forks=2),
            _make_repo("large", stars=200, forks=50),
        ]
        profile = _make_profile(repos=repos, created_at="")
        events = build_timeline_events(profile)

        repo_events = [e for e in events if e.type == REPO_CREATED]
        magnitudes = {e.title: e.magnitude for e in repo_events}
        assert magnitudes["Created small"] == 1
        assert magnitudes["Created medium"] >= 3
        assert magnitudes["Created large"] == 5


# ---------------------------------------------------------------------------
# render_timeline tests
# ---------------------------------------------------------------------------


class TestRenderTimeline:
    def test_produces_html_file(self, tmp_path: Path) -> None:
        events = [
            TimelineEvent(
                date="2024-01-15",
                type=REPO_CREATED,
                title="Created my-repo",
                description="A project",
                repo="user/my-repo",
                tags=["python"],
                magnitude=2,
            ),
        ]
        result = render_timeline(events, "testdev", tmp_path)
        assert result.exists()
        assert result.name == "github-timeline.html"

    def test_html_file_direct_path(self, tmp_path: Path) -> None:
        out = tmp_path / "my-timeline.html"
        events = [
            TimelineEvent(
                date="2024-01-15",
                type=REPO_CREATED,
                title="Created repo",
                description="Desc",
                repo="u/r",
                magnitude=1,
            ),
        ]
        result = render_timeline(events, "testdev", out)
        assert result.exists()
        assert result.name == "my-timeline.html"

    def test_self_contained_html(self, tmp_path: Path) -> None:
        events = [
            TimelineEvent(
                date="2024-01-15",
                type=REPO_CREATED,
                title="Created repo",
                description="Desc",
                repo="u/r",
                tags=["python"],
                magnitude=2,
            ),
        ]
        result = render_timeline(events, "testdev", tmp_path)
        html = result.read_text(encoding="utf-8")

        # Self-contained: no external CSS/JS references
        assert "https://" not in html
        assert "http://" not in html
        assert '<link rel="stylesheet"' not in html
        assert "<script src=" not in html

        # Has inline CSS
        assert "<style>" in html
        assert "--bg:" in html

    def test_filter_buttons_present(self, tmp_path: Path) -> None:
        events = [
            TimelineEvent(
                date="2024-01-15",
                type=REPO_CREATED,
                title="T",
                description="D",
                repo="r",
                magnitude=1,
            ),
        ]
        result = render_timeline(events, "testdev", tmp_path)
        html = result.read_text(encoding="utf-8")

        assert "filterEvents" in html
        assert 'data-type="repo_created"' in html
        assert 'data-type="first_commit"' in html
        assert 'data-type="pr_merged"' in html
        assert 'data-type="language_added"' in html
        assert 'data-type="milestone"' in html

    def test_empty_events_graceful(self, tmp_path: Path) -> None:
        result = render_timeline([], "testdev", tmp_path)
        html = result.read_text(encoding="utf-8")

        assert result.exists()
        assert "No timeline events" in html

    def test_output_written_to_correct_path(self, tmp_path: Path) -> None:
        sub = tmp_path / "deep" / "nested"
        events = [
            TimelineEvent(
                date="2024-01-01",
                type=MILESTONE,
                title="T",
                description="D",
                repo="",
                magnitude=1,
            ),
        ]
        result = render_timeline(events, "dev", sub)
        assert result.parent == sub.resolve()
        assert result.exists()

    def test_event_data_in_html(self, tmp_path: Path) -> None:
        events = [
            TimelineEvent(
                date="2024-03-15",
                type=PR_MERGED,
                title="Fix critical bug",
                description="Resolved the issue",
                repo="org/project",
                tags=["bugfix"],
                magnitude=3,
            ),
        ]
        result = render_timeline(events, "testdev", tmp_path)
        html = result.read_text(encoding="utf-8")

        assert "Fix critical bug" in html
        assert "2024-03-15" in html
        assert "org/project" in html
        assert 'data-type="pr_merged"' in html

    def test_multiple_years_have_markers(self, tmp_path: Path) -> None:
        events = [
            TimelineEvent(
                date="2022-06-01",
                type=REPO_CREATED,
                title="Old repo",
                description="D",
                repo="r",
                magnitude=1,
            ),
            TimelineEvent(
                date="2024-03-01",
                type=REPO_CREATED,
                title="New repo",
                description="D",
                repo="r",
                magnitude=1,
            ),
        ]
        result = render_timeline(events, "testdev", tmp_path)
        html = result.read_text(encoding="utf-8")

        assert "2022" in html
        assert "2024" in html
        assert "year-marker" in html
