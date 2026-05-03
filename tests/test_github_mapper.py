"""Tests for the GitHub data mapper."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from careeros.career.github.client import GitHubAPIError, GitHubClient
from careeros.career.github.mapper import (
    _extract_number,
    _slugify,
    enrich_repos,
    map_profile,
    merge_profile,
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

_REPO_A = GitHubRepo(
    name="career-os",
    full_name="testuser/career-os",
    description="Local-first career knowledge base",
    url="https://github.com/testuser/career-os",
    language="Python",
    topics=["career", "python", "cli"],
    stars=15,
    forks=3,
    is_fork=False,
    created_at="2024-01-10T00:00:00Z",
    updated_at="2024-06-01T00:00:00Z",
    visibility="public",
    license="MIT",
    size_kb=2048,
)

_REPO_B = GitHubRepo(
    name="ml-pipeline",
    full_name="testuser/ml-pipeline",
    description="Production ML serving",
    url="https://github.com/testuser/ml-pipeline",
    language="Python",
    topics=["ml", "production"],
    stars=8,
    forks=1,
    visibility="private",
)

_COMMIT_A = GitHubCommit(
    sha="abc123",
    repo="career-os",
    message="feat: add FTS5 search",
    author_date="2024-06-01T10:00:00Z",
    files_changed=5,
    additions=200,
    deletions=50,
    languages=["Python"],
    source="git_log",
)

_COMMIT_B = GitHubCommit(
    sha="def456",
    repo="career-os",
    message="fix: handle empty input",
    author_date="2024-05-30T09:00:00Z",
    files_changed=2,
    additions=10,
    deletions=3,
    languages=["Python"],
    source="git_log",
)

_COMMIT_C = GitHubCommit(
    sha="ghi789",
    repo="ml-pipeline",
    message="chore: update deps",
    author_date="2024-05-28T08:00:00Z",
    files_changed=1,
    additions=5,
    deletions=5,
    languages=["TOML"],
    source="git_log",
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
    labels=["enhancement", "search"],
)

_CONTRIB_PR = GitHubContribution(
    type="pull_request",
    repo="testuser/career-os",
    title="Implement briefing engine",
    url="https://github.com/testuser/career-os/pull/5",
    state="merged",
    created_at="2024-03-01T00:00:00Z",
    closed_at="2024-03-05T00:00:00Z",
    body="Adds relevance scoring and brief generation.",
    labels=["feature"],
)

_PROFILE = GitHubProfile(
    username="testuser",
    name="Test User",
    bio="Data scientist and ML engineer",
    company="Acme Corp",
    location="Chicago, IL",
    blog="https://example.com",
    twitter="testuser",
    public_repos=42,
    followers=100,
    following=50,
    created_at="2015-03-15T00:00:00Z",
    repos=[_REPO_A, _REPO_B],
    contributions=[_CONTRIB_ISSUE, _CONTRIB_PR],
    starred_repos=["python/cpython", "tiangolo/typer"],
)


# ---------------------------------------------------------------------------
# Tests — slugify
# ---------------------------------------------------------------------------


class TestSlugify:
    def test_basic(self) -> None:
        assert _slugify("Hello World") == "hello-world"

    def test_special_chars(self) -> None:
        assert _slugify("C++ & Rust!") == "c-rust"

    def test_strips_edges(self) -> None:
        assert _slugify("--test--") == "test"

    def test_empty(self) -> None:
        assert _slugify("") == ""


# ---------------------------------------------------------------------------
# Tests — extract_number
# ---------------------------------------------------------------------------


class TestExtractNumber:
    def test_issue_url(self) -> None:
        assert _extract_number("https://github.com/user/repo/issues/42") == "42"

    def test_pr_url(self) -> None:
        assert _extract_number("https://github.com/user/repo/pull/7") == "7"

    def test_empty(self) -> None:
        assert _extract_number("") == "0"

    def test_no_number(self) -> None:
        assert _extract_number("https://github.com/user/repo") == "0"


# ---------------------------------------------------------------------------
# Tests — merge_profile
# ---------------------------------------------------------------------------


class TestMergeProfile:
    def test_merges_commits(self) -> None:
        commits = [_COMMIT_A, _COMMIT_B]
        merged = merge_profile(_PROFILE, commits, {})
        assert len(merged.commits) == 2
        assert merged.commits[0].sha == "abc123"

    def test_updates_local_clone(self) -> None:
        local_repos = {"career-os": Path("/home/user/Git/career-os")}
        merged = merge_profile(_PROFILE, [], local_repos)

        career_repo = next(r for r in merged.repos if r.name == "career-os")
        assert career_repo.has_local_clone is True
        assert career_repo.local_path == "/home/user/Git/career-os"

        ml_repo = next(r for r in merged.repos if r.name == "ml-pipeline")
        assert ml_repo.has_local_clone is False
        assert ml_repo.local_path == ""

    def test_preserves_profile_fields(self) -> None:
        merged = merge_profile(_PROFILE, [], {})
        assert merged.username == "testuser"
        assert merged.name == "Test User"
        assert merged.bio == "Data scientist and ML engineer"
        assert merged.public_repos == 42

    def test_preserves_contributions(self) -> None:
        merged = merge_profile(_PROFILE, [], {})
        assert len(merged.contributions) == 2

    def test_preserves_starred(self) -> None:
        merged = merge_profile(_PROFILE, [], {})
        assert len(merged.starred_repos) == 2


# ---------------------------------------------------------------------------
# Tests — enrich_repos
# ---------------------------------------------------------------------------


class TestEnrichRepos:
    def test_no_client_returns_unchanged(self) -> None:
        repos, etags = enrich_repos(None, [_REPO_A], {})
        assert repos == [_REPO_A]
        assert etags == {}

    def test_unauthenticated_client_returns_unchanged(self) -> None:
        client = MagicMock(spec=GitHubClient)
        client.authenticated = False
        repos, etags = enrich_repos(client, [_REPO_A], {})
        assert repos == [_REPO_A]
        assert etags == {}

    def test_enriches_topics_and_languages(self) -> None:
        client = MagicMock(spec=GitHubClient)
        client.authenticated = True

        # Mock repo GET
        client.get.side_effect = [
            # First call: repo metadata
            (
                {
                    "topics": ["career", "python", "cli", "sqlite"],
                    "language": "Python",
                },
                '"etag-repo-1"',
            ),
            # Second call: languages
            ({"Python": 80000, "Shell": 5000}, '"etag-lang-1"'),
        ]

        repos, etags = enrich_repos(client, [_REPO_A], {})

        assert len(repos) == 1
        assert "sqlite" in repos[0].topics
        assert repos[0].languages == {"Python": 80000, "Shell": 5000}
        assert etags["testuser/career-os"] == '"etag-repo-1"'
        assert etags["testuser/career-os/languages"] == '"etag-lang-1"'

    def test_uses_etags(self) -> None:
        client = MagicMock(spec=GitHubClient)
        client.authenticated = True

        existing_etags = {"testuser/career-os": '"old-etag"'}

        # 304 Not Modified
        client.get.side_effect = [
            (None, '"old-etag"'),  # repo: not modified
        ]

        repos, etags = enrich_repos(client, [_REPO_A], existing_etags)
        assert repos[0] == _REPO_A  # unchanged
        assert etags["testuser/career-os"] == '"old-etag"'

    def test_api_error_degrades_gracefully(self) -> None:
        client = MagicMock(spec=GitHubClient)
        client.authenticated = True

        client.get.side_effect = GitHubAPIError(
            403, "rate limit exceeded", "/repos/testuser/career-os"
        )

        repos, _etags = enrich_repos(client, [_REPO_A], {})
        assert repos == [_REPO_A]  # unchanged, no crash


# ---------------------------------------------------------------------------
# Tests — map_profile
# ---------------------------------------------------------------------------


class TestMapProfile:
    @pytest.fixture()
    def db_root(self, tmp_path: Path) -> Path:
        return tmp_path / "db"

    def test_writes_profile_doc(self, db_root: Path) -> None:
        profile = _PROFILE
        written = map_profile(profile, db_root)

        profile_path = db_root / "tester" / "github" / "profile.md"
        assert profile_path in written
        assert profile_path.exists()

        content = profile_path.read_text()
        assert "kind: profile" in content
        assert "source: github" in content
        assert "Test User" in content

    def test_writes_repo_docs(self, db_root: Path) -> None:
        profile = _PROFILE
        written = map_profile(profile, db_root)

        repo_dir = db_root / "tester" / "github" / "repos"
        assert repo_dir.exists()

        career_path = repo_dir / "career-os.md"
        assert career_path in written
        assert career_path.exists()

        content = career_path.read_text()
        assert "kind: project" in content
        assert "source: github" in content
        assert "github_url: https://github.com/testuser/career-os" in content
        assert "github_stars: 15" in content
        assert "github_language: Python" in content

    def test_repo_doc_tags(self, db_root: Path) -> None:
        map_profile(_PROFILE, db_root)
        content = (db_root / "tester" / "github" / "repos" / "career-os.md").read_text()
        assert "  - github" in content
        assert "  - python" in content

    def test_writes_contribution_docs(self, db_root: Path) -> None:
        profile = _PROFILE
        written = map_profile(profile, db_root)

        contrib_dir = db_root / "tester" / "github" / "contributions"
        assert contrib_dir.exists()

        # Issue
        issue_path = contrib_dir / "issue-career-os-1.md"
        assert issue_path in written
        content = issue_path.read_text()
        assert "kind: story" in content
        assert "Add FTS5 support" in content

        # PR
        pr_path = contrib_dir / "pull-request-career-os-5.md"
        assert pr_path in written
        content = pr_path.read_text()
        assert "kind: accomplishment" in content
        assert "Implement briefing engine" in content

    def test_writes_commit_summary(self, db_root: Path) -> None:
        from dataclasses import replace

        profile = replace(_PROFILE, commits=[_COMMIT_A, _COMMIT_B, _COMMIT_C])
        written = map_profile(profile, db_root)

        commit_path = db_root / "tester" / "github" / "commit-log.md"
        assert commit_path in written
        assert commit_path.exists()

        content = commit_path.read_text()
        assert "kind: accomplishment" in content
        assert "Total commits: 3" in content
        assert "Total additions: 215" in content
        assert "career-os: 2 commits" in content

    def test_no_commits_skips_summary(self, db_root: Path) -> None:
        written = map_profile(_PROFILE, db_root)
        commit_path = db_root / "tester" / "github" / "commit-log.md"
        assert commit_path not in written

    def test_writes_raw_snapshot(self, db_root: Path) -> None:
        written = map_profile(_PROFILE, db_root)

        raw_path = db_root / "tester" / "github" / "raw" / "export-snapshot.json"
        assert raw_path in written
        assert raw_path.exists()

        data = json.loads(raw_path.read_text())
        assert data["username"] == "testuser"
        assert len(data["repos"]) == 2

    def test_skip_mode_preserves_existing(self, db_root: Path) -> None:
        # First write
        written_1 = map_profile(_PROFILE, db_root, mode="skip")
        assert len(written_1) > 0

        # Modify a file
        profile_path = db_root / "tester" / "github" / "profile.md"
        profile_path.write_text("CUSTOM CONTENT")

        # Second write with skip
        written_2 = map_profile(_PROFILE, db_root, mode="skip")
        assert len(written_2) == 0

        # Content preserved
        assert profile_path.read_text() == "CUSTOM CONTENT"

    def test_overwrite_mode_replaces(self, db_root: Path) -> None:
        # First write
        map_profile(_PROFILE, db_root, mode="skip")

        # Modify a file
        profile_path = db_root / "tester" / "github" / "profile.md"
        profile_path.write_text("CUSTOM CONTENT")

        # Second write with overwrite
        written = map_profile(_PROFILE, db_root, mode="overwrite")
        assert len(written) > 0

        # Content replaced
        content = profile_path.read_text()
        assert content != "CUSTOM CONTENT"
        assert "Test User" in content

    def test_empty_username_skips_profile_doc(self, db_root: Path) -> None:
        from dataclasses import replace

        empty_profile = replace(_PROFILE, username="", repos=[], contributions=[])
        written = map_profile(empty_profile, db_root)

        profile_path = db_root / "tester" / "github" / "profile.md"
        assert profile_path not in written

    def test_empty_repo_name_skipped(self, db_root: Path) -> None:
        from dataclasses import replace

        bad_repo = GitHubRepo(name="", full_name="")
        profile = replace(_PROFILE, repos=[bad_repo], contributions=[])
        map_profile(profile, db_root)

        # Should not create a repo doc for empty-named repo
        repo_files = list((db_root / "tester" / "github" / "repos").glob("*.md"))
        assert len(repo_files) == 0

    def test_profile_doc_has_stats(self, db_root: Path) -> None:
        map_profile(_PROFILE, db_root)
        content = (db_root / "tester" / "github" / "profile.md").read_text()
        assert "Public repos: 42" in content
        assert "Followers: 100" in content

    def test_contribution_collision_handling(self, db_root: Path) -> None:
        """Duplicate contribution URLs get unique slugs."""
        from dataclasses import replace

        # Two contributions with the same URL
        contrib1 = _CONTRIB_ISSUE
        contrib2 = replace(
            _CONTRIB_ISSUE, title="Duplicate issue", body="Different body"
        )
        profile = replace(
            _PROFILE, contributions=[contrib1, contrib2], repos=[]
        )

        written = map_profile(profile, db_root)
        contrib_files = [
            p for p in written
            if "contributions" in str(p)
        ]
        assert len(contrib_files) == 2
        names = {p.name for p in contrib_files}
        assert len(names) == 2  # unique filenames
