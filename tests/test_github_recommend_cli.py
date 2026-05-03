"""Tests for the GitHub recommend CLI command."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from careeros.career.github.cli import app
from careeros.career.github.models import (
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
)

runner = CliRunner()


# ---------------------------------------------------------------------------
# Test data builders
# ---------------------------------------------------------------------------


def _test_profile() -> GitHubProfile:
    """Build a test profile for CLI tests."""
    repos = [
        GitHubRepo(
            name="ml-pipeline",
            full_name="testuser/ml-pipeline",
            description="Production ML pipeline for NLP tasks",
            url="https://github.com/testuser/ml-pipeline",
            language="Python",
            languages={"Python": 50000, "Shell": 2000},
            topics=["machine-learning", "nlp", "pytorch"],
            stars=25,
            forks=3,
            pushed_at="2025-11-01",
            created_at="2024-01-15",
            license="MIT",
        ),
        GitHubRepo(
            name="old-project",
            full_name="testuser/old-project",
            description="",
            url="https://github.com/testuser/old-project",
            language="JavaScript",
            stars=0,
            pushed_at="2020-01-01",
            created_at="2019-06-01",
        ),
        GitHubRepo(
            name="no-topics-repo",
            full_name="testuser/no-topics-repo",
            description="A utility library",
            url="https://github.com/testuser/no-topics-repo",
            language="Python",
            stars=2,
            pushed_at="2025-10-01",
            created_at="2024-06-01",
            license="Apache-2.0",
        ),
    ]
    commits = [
        GitHubCommit(
            sha=f"abc{i}",
            repo="ml-pipeline",
            message=f"feat: add feature {i}",
            author_date=f"2025-{(i % 12) + 1:02d}-15",
            languages=["Python"],
        )
        for i in range(50)
    ]
    contributions = [
        GitHubContribution(
            type="pull_request",
            repo="org/ml-framework",
            title=f"PR #{i}: fix bug",
            created_at=f"2025-{(i % 12) + 1:02d}-10",
            state="merged",
        )
        for i in range(5)
    ]
    return GitHubProfile(
        username="testuser",
        name="Test User",
        bio="ML Engineer | Deep Learning",
        company="TestCorp",
        location="San Diego, CA",
        repos=repos,
        commits=commits,
        contributions=contributions,
        pinned_repos=["ml-pipeline"],
        starred_repos=["pytorch/pytorch"],
    )


def _write_snapshot(root: Path) -> None:
    """Write a minimal export-snapshot.json to the test db root."""
    profile = _test_profile()
    snapshot = {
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
    raw_dir = root / "tester" / "github" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "export-snapshot.json").write_text(
        json.dumps(snapshot), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRecommendCommand:
    """Tests for the github recommend CLI command."""

    def test_no_snapshot_exits_1(self, tmp_path: Path) -> None:
        """Without snapshot data, exits 1 with error."""
        result = runner.invoke(app, ["recommend", "--root", str(tmp_path / "db")])
        assert result.exit_code == 1
        assert "No GitHub snapshot found" in result.output

    def test_default_table_output(self, tmp_path: Path) -> None:
        """Default invocation produces table output."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(app, ["recommend", "--root", str(db_root)])
        assert result.exit_code == 0, result.output
        # Table output includes the columns
        assert "Priority" in result.output
        assert "Category" in result.output
        assert "Action" in result.output
        assert "Title" in result.output
        assert "Effort" in result.output
        assert "recommendation(s) total" in result.output

    def test_markdown_format(self, tmp_path: Path) -> None:
        """--format markdown outputs markdown to stdout."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            ["recommend", "--root", str(db_root), "--format", "markdown"],
        )
        assert result.exit_code == 0, result.output
        assert "# GitHub Profile Recommendations" in result.output
        assert "kind: job_note" in result.output
        assert "source: github" in result.output

    def test_category_filter_signal(self, tmp_path: Path) -> None:
        """--category signal filters to signal recommendations only."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--format",
                "markdown",
                "--category",
                "signal",
            ],
        )
        assert result.exit_code == 0, result.output
        assert "Signal Enhancement" in result.output
        # Should not have other categories
        assert "## Visibility" not in result.output
        assert "## Communities" not in result.output

    def test_category_filter_community(self, tmp_path: Path) -> None:
        """--category community filters to community recommendations."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--format",
                "markdown",
                "--category",
                "community",
            ],
        )
        assert result.exit_code == 0, result.output
        assert "Communities" in result.output
        assert "## Signal Enhancement" not in result.output

    def test_invalid_category_exits_1(self, tmp_path: Path) -> None:
        """Invalid --category value exits 1."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--category",
                "invalid",
            ],
        )
        assert result.exit_code == 1
        assert "Invalid category" in result.output

    def test_priority_filter_high(self, tmp_path: Path) -> None:
        """--priority high filters to high-priority recommendations."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--format",
                "markdown",
                "--priority",
                "high",
            ],
        )
        assert result.exit_code == 0, result.output
        # All visible recs should be HIGH
        assert "[HIGH]" in result.output
        assert "[MEDIUM]" not in result.output
        assert "[LOW]" not in result.output

    def test_invalid_priority_exits_1(self, tmp_path: Path) -> None:
        """Invalid --priority value exits 1."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--priority",
                "critical",
            ],
        )
        assert result.exit_code == 1
        assert "Invalid priority" in result.output

    def test_write_creates_file(self, tmp_path: Path) -> None:
        """--write creates recommendations.md with correct frontmatter."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            ["recommend", "--root", str(db_root), "--write"],
        )
        assert result.exit_code == 0, result.output
        assert "Recommendations written" in result.output

        out_path = db_root / "tester" / "github" / "recommendations.md"
        assert out_path.exists()

        content = out_path.read_text(encoding="utf-8")
        assert "---" in content
        assert "kind: job_note" in content
        assert "source: github" in content
        assert "tags: [github, recommendations, profile-optimization]" in content
        assert "# GitHub Profile Recommendations" in content

    def test_write_with_filters(self, tmp_path: Path) -> None:
        """--write respects --category and --priority filters."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--write",
                "--category",
                "signal",
                "--priority",
                "high",
            ],
        )
        assert result.exit_code == 0, result.output

        out_path = db_root / "tester" / "github" / "recommendations.md"
        assert out_path.exists()

        content = out_path.read_text(encoding="utf-8")
        assert "Signal Enhancement" in content
        assert "[HIGH]" in content
        # Should not contain other categories or priorities
        assert "## Visibility" not in content
        assert "## Communities" not in content

    def test_combined_category_and_priority(self, tmp_path: Path) -> None:
        """Both --category and --priority filters work together."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            [
                "recommend",
                "--root",
                str(db_root),
                "--format",
                "markdown",
                "--category",
                "signal",
                "--priority",
                "medium",
            ],
        )
        assert result.exit_code == 0, result.output
        # Should only show signal + medium recs
        if "[MEDIUM]" in result.output:
            assert "Signal Enhancement" in result.output
            assert "[HIGH]" not in result.output
            assert "[LOW]" not in result.output


class TestRecommendMarkdownRenderer:
    """Tests for render_recommendations_markdown() via CLI output."""

    def test_frontmatter_structure(self, tmp_path: Path) -> None:
        """Markdown output has valid frontmatter."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            ["recommend", "--root", str(db_root), "--format", "markdown"],
        )
        assert result.exit_code == 0
        output = result.output
        # Frontmatter delimiters
        assert output.count("---") >= 2
        assert 'title: "GitHub Profile Recommendations"' in output
        assert "generated_at:" in output

    def test_category_headings_present(self, tmp_path: Path) -> None:
        """Markdown contains expected category headings."""
        db_root = tmp_path / "db"
        _write_snapshot(db_root)

        result = runner.invoke(
            app,
            ["recommend", "--root", str(db_root), "--format", "markdown"],
        )
        assert result.exit_code == 0
        # At minimum, signal recs are generated for any profile
        assert "## Signal Enhancement" in result.output
