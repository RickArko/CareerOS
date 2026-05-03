"""Tests for GitHub data models."""

from __future__ import annotations

from careeros.career.github.models import (
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
)


class TestGitHubRepo:
    def test_minimal_construction(self) -> None:
        repo = GitHubRepo(name="careeros", full_name="user/careeros")
        assert repo.name == "careeros"
        assert repo.full_name == "user/careeros"

    def test_defaults(self) -> None:
        repo = GitHubRepo(name="r", full_name="u/r")
        assert repo.description == ""
        assert repo.url == ""
        assert repo.language == ""
        assert repo.languages == {}
        assert repo.topics == []
        assert repo.stars == 0
        assert repo.forks == 0
        assert repo.is_fork is False
        assert repo.created_at == ""
        assert repo.updated_at == ""
        assert repo.pushed_at == ""
        assert repo.default_branch == "main"
        assert repo.visibility == "public"
        assert repo.license == ""
        assert repo.size_kb == 0
        assert repo.has_local_clone is False
        assert repo.local_path == ""

    def test_full_construction(self) -> None:
        repo = GitHubRepo(
            name="ml-pipeline",
            full_name="user/ml-pipeline",
            description="Production ML pipeline",
            url="https://github.com/user/ml-pipeline",
            language="Python",
            languages={"Python": 50000, "SQL": 3000},
            topics=["machine-learning", "python", "mlops"],
            stars=42,
            forks=5,
            is_fork=False,
            created_at="2023-01-15T00:00:00Z",
            updated_at="2024-06-01T00:00:00Z",
            pushed_at="2024-06-01T00:00:00Z",
            default_branch="main",
            visibility="public",
            license="MIT",
            size_kb=1024,
            has_local_clone=True,
            local_path="/home/user/Git/ml-pipeline",
        )
        assert repo.language == "Python"
        assert repo.languages["Python"] == 50000
        assert "machine-learning" in repo.topics
        assert repo.has_local_clone is True
        assert repo.local_path == "/home/user/Git/ml-pipeline"

    def test_frozen(self) -> None:
        repo = GitHubRepo(name="r", full_name="u/r")
        try:
            repo.name = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised FrozenInstanceError")
        except AttributeError:
            pass


class TestGitHubCommit:
    def test_minimal_construction(self) -> None:
        commit = GitHubCommit(sha="abc123", repo="myrepo")
        assert commit.sha == "abc123"
        assert commit.repo == "myrepo"

    def test_defaults(self) -> None:
        commit = GitHubCommit(sha="a", repo="r")
        assert commit.message == ""
        assert commit.author_date == ""
        assert commit.files_changed == 0
        assert commit.additions == 0
        assert commit.deletions == 0
        assert commit.languages == []
        assert commit.source == "git_log"

    def test_source_field(self) -> None:
        git_commit = GitHubCommit(sha="a", repo="r", source="git_log")
        export_commit = GitHubCommit(sha="b", repo="r", source="export")
        assert git_commit.source == "git_log"
        assert export_commit.source == "export"

    def test_with_stats(self) -> None:
        commit = GitHubCommit(
            sha="abc123",
            repo="ml-pipeline",
            message="feat: add training loop",
            author_date="2024-03-15T10:30:00-07:00",
            files_changed=3,
            additions=150,
            deletions=20,
            languages=["Python", "YAML"],
        )
        assert commit.files_changed == 3
        assert commit.additions == 150
        assert "Python" in commit.languages


class TestGitHubContribution:
    def test_minimal_construction(self) -> None:
        contrib = GitHubContribution(type="pr", repo="org/repo")
        assert contrib.type == "pr"
        assert contrib.repo == "org/repo"

    def test_defaults(self) -> None:
        contrib = GitHubContribution(type="issue", repo="r")
        assert contrib.title == ""
        assert contrib.url == ""
        assert contrib.state == ""
        assert contrib.created_at == ""
        assert contrib.closed_at == ""
        assert contrib.body == ""
        assert contrib.labels == []

    def test_full_pr(self) -> None:
        contrib = GitHubContribution(
            type="pr",
            repo="pytorch/pytorch",
            title="Fix gradient computation",
            url="https://github.com/pytorch/pytorch/pull/123",
            state="merged",
            created_at="2024-01-10T00:00:00Z",
            closed_at="2024-01-12T00:00:00Z",
            body="Fixes edge case in backward pass.",
            labels=["bug", "high-priority"],
        )
        assert contrib.state == "merged"
        assert "bug" in contrib.labels


class TestGitHubProfile:
    def test_minimal_construction(self) -> None:
        profile = GitHubProfile(username="testuser")
        assert profile.username == "testuser"

    def test_defaults(self) -> None:
        profile = GitHubProfile(username="u")
        assert profile.name == ""
        assert profile.bio == ""
        assert profile.company == ""
        assert profile.location == ""
        assert profile.blog == ""
        assert profile.twitter == ""
        assert profile.public_repos == 0
        assert profile.followers == 0
        assert profile.following == 0
        assert profile.created_at == ""
        assert profile.avatar_url == ""
        assert profile.repos == []
        assert profile.commits == []
        assert profile.contributions == []
        assert profile.pinned_repos == []
        assert profile.starred_repos == []
        assert profile.metadata == {}

    def test_with_data(self) -> None:
        repo = GitHubRepo(name="r", full_name="u/r")
        commit = GitHubCommit(sha="a", repo="r")
        contrib = GitHubContribution(type="pr", repo="r")
        profile = GitHubProfile(
            username="test.user",
            name="Test User",
            bio="ML/AI Engineer",
            location="San Diego, CA",
            repos=[repo],
            commits=[commit],
            contributions=[contrib],
            pinned_repos=["r"],
            starred_repos=["pytorch/pytorch"],
            metadata={"import_source": "export"},
        )
        assert len(profile.repos) == 1
        assert len(profile.commits) == 1
        assert len(profile.contributions) == 1
        assert profile.pinned_repos == ["r"]
        assert profile.metadata["import_source"] == "export"

    def test_frozen(self) -> None:
        profile = GitHubProfile(username="u")
        try:
            profile.username = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised FrozenInstanceError")
        except AttributeError:
            pass
