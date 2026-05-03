"""Tests for the Developer Story generator and CLI integration."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from careeros.career.github.analyzer import analyze_developer
from careeros.career.github.cli import app
from careeros.career.github.models import (
    ActivityPeriod,
    DeveloperAnalysis,
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
    GrowthMilestone,
    LanguageTrend,
)
from careeros.career.github.story import generate_story, write_story

runner = CliRunner()

# ---------------------------------------------------------------------------
# Synthetic test data (mirrors test_github_analyzer.py patterns)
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
        sha="aaa333",
        repo="career-os",
        message="feat: briefing engine",
        author_date="2024-06-01T10:00:00Z",
        files_changed=6,
        additions=350,
        deletions=20,
        languages=["Python"],
    ),
]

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

_PROFILE = GitHubProfile(
    username="testuser",
    name="Test User",
    bio="Python developer building tools",
    company="TestCo",
    created_at="2015-03-15T00:00:00Z",
    public_repos=2,
    repos=[_REPO_PYTHON, _REPO_TS],
    commits=list(_COMMITS),
    contributions=[_CONTRIB_PR_OSS],
)

_EMPTY_PROFILE = GitHubProfile(username="ghost")


def _make_analysis(profile: GitHubProfile = _PROFILE) -> DeveloperAnalysis:
    """Helper to produce an analysis from a profile."""
    return analyze_developer(profile)


# ---------------------------------------------------------------------------
# Tests — story content sections
# ---------------------------------------------------------------------------


class TestStorySections:
    """Verify the generated story contains all 6 required sections."""

    def test_contains_all_sections(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "## Overview" in story
        assert "## Journey Timeline" in story
        assert "## Technical Evolution" in story
        assert "## Key Milestones" in story
        assert "## Top Projects" in story
        assert "## Skills Profile" in story

    def test_has_title(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "# Developer Story: testuser" in story


# ---------------------------------------------------------------------------
# Tests — frontmatter
# ---------------------------------------------------------------------------


class TestFrontmatter:
    """Verify frontmatter is valid with required fields."""

    def test_frontmatter_has_kind(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "kind: story" in story

    def test_frontmatter_has_source(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "source: github" in story

    def test_frontmatter_has_tags(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "tags: [github, developer-story, narrative]" in story

    def test_frontmatter_has_generated_at(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "generated_at:" in story

    def test_frontmatter_delimiters(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert story.startswith("---\n")
        # Should have closing delimiter
        parts = story.split("---")
        assert len(parts) >= 3  # before, frontmatter, after

    def test_frontmatter_has_title_field(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert 'title: "Developer Story: testuser"' in story


# ---------------------------------------------------------------------------
# Tests — overview section
# ---------------------------------------------------------------------------


class TestOverview:
    """Verify the overview section content."""

    def test_overview_mentions_active_since(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "Active since" in story

    def test_overview_mentions_repos(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "2 repos" in story

    def test_overview_mentions_commits(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "4 commits" in story

    def test_overview_mentions_languages(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "languages" in story.lower()

    def test_overview_includes_bio(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "Python developer building tools" in story


# ---------------------------------------------------------------------------
# Tests — timeline section
# ---------------------------------------------------------------------------


class TestTimeline:
    """Verify the journey timeline section."""

    def test_timeline_has_periods(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Should have at least one timeline entry with date range
        assert " to " in story

    def test_timeline_ordered_chronologically(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Extract date ranges from timeline entries
        lines = story.split("\n")
        timeline_started = False
        dates: list[str] = []
        for line in lines:
            if "## Journey Timeline" in line:
                timeline_started = True
                continue
            if timeline_started and line.startswith("##"):
                break
            if timeline_started and line.startswith("- **"):
                # Extract start date from "- **YYYY-MM-DD to ..."
                date_part = line.split("**")[1]
                start_date = date_part.split(" to ")[0]
                dates.append(start_date)
        assert dates == sorted(dates), f"Timeline not chronological: {dates}"

    def test_timeline_includes_label(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Extract only lines from the Journey Timeline section
        lines = story.split("\n")
        timeline_started = False
        timeline_lines: list[str] = []
        for line in lines:
            if "## Journey Timeline" in line:
                timeline_started = True
                continue
            if timeline_started and line.startswith("##"):
                break
            if timeline_started and line.startswith("- **"):
                timeline_lines.append(line)
        assert len(timeline_lines) > 0
        for line in timeline_lines:
            # After the date range, there should be " -- label"
            assert " -- " in line


# ---------------------------------------------------------------------------
# Tests — milestones section
# ---------------------------------------------------------------------------


class TestMilestones:
    """Verify milestones are rendered with dates."""

    def test_milestones_have_dates(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        lines = story.split("\n")
        milestone_started = False
        milestone_lines: list[str] = []
        for line in lines:
            if "## Key Milestones" in line:
                milestone_started = True
                continue
            if milestone_started and line.startswith("##"):
                break
            if milestone_started and line.startswith("- **"):
                milestone_lines.append(line)

        assert len(milestone_lines) > 0, "No milestones rendered"
        for line in milestone_lines:
            # Date should be in bold at start: "- **YYYY-MM-DD**"
            date_part = line.split("**")[1]
            assert len(date_part) == 10, f"Invalid date format: {date_part}"

    def test_milestones_include_type_label(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Should have bracketed type labels
        assert "[First Commit]" in story or "[New Language]" in story


# ---------------------------------------------------------------------------
# Tests — top projects section
# ---------------------------------------------------------------------------


class TestTopProjects:
    """Verify top projects include stats."""

    def test_projects_include_language(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Top projects should mention the primary language
        lines = story.split("\n")
        project_started = False
        project_lines: list[str] = []
        for line in lines:
            if "## Top Projects" in line:
                project_started = True
                continue
            if project_started and line.startswith("##"):
                break
            if project_started and line.startswith("- **"):
                project_lines.append(line)

        assert len(project_lines) > 0
        # At least one project should mention a language
        has_language = any("language:" in line for line in project_lines)
        assert has_language, "No project includes language info"

    def test_projects_include_stars(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # career-os has 15 stars
        assert "15 stars" in story

    def test_projects_include_commits(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Top projects section should have commit counts
        assert "commits" in story

    def test_projects_include_repo_name(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        assert "career-os" in story


# ---------------------------------------------------------------------------
# Tests — skills profile section
# ---------------------------------------------------------------------------


class TestSkillsProfile:
    """Verify skills are grouped by category."""

    def test_skills_grouped(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Should have at least one category header
        assert "### Languages" in story or "### Frameworks" in story

    def test_skills_include_python(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Python should appear in the skills section
        assert "Python" in story

    def test_skills_organized_by_category(self) -> None:
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # Check that category headings are present
        lines = story.split("\n")
        skills_started = False
        category_headers: list[str] = []
        for line in lines:
            if "## Skills Profile" in line:
                skills_started = True
                continue
            if skills_started and line.startswith("## ") and not line.startswith("###"):
                break
            if skills_started and line.startswith("### "):
                category_headers.append(line)

        assert len(category_headers) > 0, "No category headers in skills section"


# ---------------------------------------------------------------------------
# Tests — empty data (graceful handling)
# ---------------------------------------------------------------------------


class TestEmptyData:
    """Verify empty profiles produce graceful output without crashes."""

    def test_empty_profile_no_crash(self) -> None:
        analysis = _make_analysis(_EMPTY_PROFILE)
        story = generate_story(analysis, _EMPTY_PROFILE)
        assert isinstance(story, str)
        assert len(story) > 0

    def test_empty_profile_has_all_sections(self) -> None:
        analysis = _make_analysis(_EMPTY_PROFILE)
        story = generate_story(analysis, _EMPTY_PROFILE)
        assert "## Overview" in story
        assert "## Journey Timeline" in story
        assert "## Technical Evolution" in story
        assert "## Key Milestones" in story
        assert "## Top Projects" in story
        assert "## Skills Profile" in story

    def test_empty_profile_has_no_data_messages(self) -> None:
        analysis = _make_analysis(_EMPTY_PROFILE)
        story = generate_story(analysis, _EMPTY_PROFILE)
        # Should have graceful messages instead of empty sections
        assert "No activity data available" in story or "no languages" in story
        assert "No activity periods recorded" in story
        assert "No language data available" in story
        assert "No milestones identified" in story
        assert "No project data available" in story
        assert "No skills data extracted" in story

    def test_empty_profile_has_valid_frontmatter(self) -> None:
        analysis = _make_analysis(_EMPTY_PROFILE)
        story = generate_story(analysis, _EMPTY_PROFILE)
        assert story.startswith("---\n")
        assert "kind: story" in story
        assert "source: github" in story

    def test_profile_no_commits(self) -> None:
        """Profile with repos but no commits doesn't crash."""
        profile = GitHubProfile(
            username="repoonly",
            repos=[_REPO_PYTHON],
        )
        analysis = _make_analysis(profile)
        story = generate_story(analysis, profile)
        assert "## Top Projects" in story
        assert "career-os" in story

    def test_profile_no_repos(self) -> None:
        """Profile with commits but no repos doesn't crash."""
        profile = GitHubProfile(
            username="commitonly",
            commits=_COMMITS[:1],
        )
        analysis = _make_analysis(profile)
        story = generate_story(analysis, profile)
        assert "## Key Milestones" in story


# ---------------------------------------------------------------------------
# Tests — write_story
# ---------------------------------------------------------------------------


class TestWriteStory:
    """Test filesystem write behavior."""

    def test_write_creates_file(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        result = write_story(story, root)
        assert result is not None
        assert result.exists()
        assert result.name == "developer-story.md"
        content = result.read_text(encoding="utf-8")
        assert "## Overview" in content

    def test_write_creates_parent_dirs(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        result = write_story(story, root)
        assert result is not None
        assert (root / "tester" / "github").is_dir()

    def test_write_skip_existing(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # First write
        write_story(story, root, mode="overwrite")
        # Second write with skip
        result = write_story(story, root, mode="skip")
        assert result is None

    def test_write_overwrite_existing(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        # First write
        first = write_story(story, root, mode="overwrite")
        assert first is not None
        # Second write with overwrite
        second = write_story(story, root, mode="overwrite")
        assert second is not None
        assert second.exists()

    def test_write_path_location(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        analysis = _make_analysis()
        story = generate_story(analysis, _PROFILE)
        result = write_story(story, root)
        assert result is not None
        expected = root / "tester" / "github" / "developer-story.md"
        assert result == expected


# ---------------------------------------------------------------------------
# Tests — CLI integration
# ---------------------------------------------------------------------------


def _create_snapshot(root: Path) -> None:
    """Write a minimal export-snapshot.json for CLI testing."""
    snapshot_dir = root / "tester" / "github" / "raw"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "username": "testuser",
        "name": "Test User",
        "bio": "Python developer",
        "created_at": "2015-03-15T00:00:00Z",
        "public_repos": 2,
        "repos": [
            {
                "name": "career-os",
                "full_name": "testuser/career-os",
                "description": "Career knowledge base",
                "language": "Python",
                "languages": {"Python": 80000},
                "topics": ["python", "cli"],
                "stars": 15,
                "created_at": "2024-01-10T00:00:00Z",
                "updated_at": "2024-06-01T00:00:00Z",
            },
        ],
        "commits": [
            {
                "sha": "abc123",
                "repo": "career-os",
                "message": "feat: initial commit",
                "author_date": "2024-01-15T10:00:00Z",
                "languages": ["Python"],
            },
        ],
        "contributions": [],
    }
    (snapshot_dir / "export-snapshot.json").write_text(
        json.dumps(snapshot), encoding="utf-8"
    )


class TestCLI:
    """Test the CLI story command."""

    def test_story_writes_file(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        _create_snapshot(root)
        result = runner.invoke(app, ["story", "--root", str(root)])
        assert result.exit_code == 0, result.output
        assert "Developer story written" in result.output
        out_path = root / "tester" / "github" / "developer-story.md"
        assert out_path.exists()

    def test_story_skip_existing(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        _create_snapshot(root)
        # First run
        runner.invoke(app, ["story", "--root", str(root)])
        # Second run (skip mode)
        result = runner.invoke(app, ["story", "--root", str(root)])
        assert result.exit_code == 0
        assert "already exists" in result.output

    def test_story_overwrite(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        _create_snapshot(root)
        # First run
        runner.invoke(app, ["story", "--root", str(root)])
        # Second run with overwrite
        result = runner.invoke(
            app, ["story", "--root", str(root), "--mode", "overwrite"]
        )
        assert result.exit_code == 0
        assert "Developer story written" in result.output

    def test_story_custom_output(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        _create_snapshot(root)
        custom = tmp_path / "custom" / "story.md"
        result = runner.invoke(
            app, ["story", "--root", str(root), "--output", str(custom)]
        )
        assert result.exit_code == 0
        assert "Developer story written" in result.output
        assert custom.exists()
        content = custom.read_text(encoding="utf-8")
        assert "## Overview" in content

    def test_story_no_snapshot_exits_1(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        result = runner.invoke(app, ["story", "--root", str(root)])
        assert result.exit_code == 1

    def test_story_prints_analyzing(self, tmp_path: Path) -> None:
        root = tmp_path / "db"
        _create_snapshot(root)
        result = runner.invoke(app, ["story", "--root", str(root)])
        assert "Analyzing" in result.output


# ---------------------------------------------------------------------------
# Tests — DeveloperAnalysis with manually constructed data
# ---------------------------------------------------------------------------


class TestWithManualAnalysis:
    """Test generate_story with manually constructed DeveloperAnalysis."""

    def test_manual_analysis_renders(self) -> None:
        analysis = DeveloperAnalysis(
            username="manual",
            total_commits=100,
            total_prs=10,
            total_repos=5,
            active_since="2020-01-01",
            most_recent="2024-12-31",
            language_trends=[
                LanguageTrend(
                    language="python",
                    first_seen="2020-01-01",
                    last_seen="2024-12-31",
                    commit_count=80,
                    bytes_total=500000,
                ),
                LanguageTrend(
                    language="rust",
                    first_seen="2023-06-01",
                    last_seen="2024-12-31",
                    commit_count=20,
                    bytes_total=100000,
                ),
            ],
            activity_periods=[
                ActivityPeriod(
                    start="2024-01-01",
                    end="2024-03-31",
                    repos_active=["project-a"],
                    commits=30,
                    prs=5,
                    primary_languages=["python"],
                    label="Python focus",
                ),
            ],
            milestones=[
                GrowthMilestone(
                    date="2020-01-15",
                    type="first_commit",
                    description="First commit in project-a: initial setup",
                    repo="project-a",
                ),
                GrowthMilestone(
                    date="2023-06-01",
                    type="new_language",
                    description="First use of rust in systems-lib",
                    repo="systems-lib",
                ),
            ],
            top_repos_by_commits=[("project-a", 50), ("systems-lib", 20)],
            primary_languages=["python", "rust"],
            skills_extracted=["Python", "Rust", "Docker", "AWS"],
        )
        profile = GitHubProfile(
            username="manual",
            repos=[
                GitHubRepo(
                    name="project-a",
                    full_name="manual/project-a",
                    description="A Python project",
                    language="Python",
                    stars=10,
                    topics=["python"],
                ),
                GitHubRepo(
                    name="systems-lib",
                    full_name="manual/systems-lib",
                    description="Rust systems library",
                    language="Rust",
                    stars=3,
                ),
            ],
        )
        story = generate_story(analysis, profile)
        assert "100 commits" in story
        assert "5 repos" in story
        assert "Python" in story
        assert "Rust" in story
        assert "[First Commit]" in story
        assert "[New Language]" in story
