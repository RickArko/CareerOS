"""Tests for GitHub data export parser."""

from __future__ import annotations

import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from careeros.career.github.export_parser import (
    _extract_repo_from_url,
    _parse_contributions,
    _parse_profile,
    _parse_repositories,
    _parse_stars,
    parse_github_export,
)
from careeros.career.github.models import GitHubProfile

# ---------------------------------------------------------------------------
# Synthetic export data
# ---------------------------------------------------------------------------

_USER_DATA: dict = {
    "login": "testuser",
    "name": "Test User",
    "bio": "Data scientist and ML engineer",
    "company": "Acme Corp",
    "location": "Chicago, IL",
    "blog": "https://example.com",
    "twitter_username": "testuser",
    "public_repos": 42,
    "followers": 100,
    "following": 50,
    "created_at": "2015-03-15T00:00:00Z",
    "avatar_url": "https://avatars.githubusercontent.com/u/12345",
}

_REPO_DATA: list[dict] = [
    {
        "name": "career-os",
        "full_name": "testuser/career-os",
        "description": "Local-first career knowledge base",
        "html_url": "https://github.com/testuser/career-os",
        "language": "Python",
        "topics": ["career", "python", "cli"],
        "stargazers_count": 15,
        "forks_count": 3,
        "fork": False,
        "created_at": "2024-01-10T00:00:00Z",
        "updated_at": "2024-06-01T00:00:00Z",
        "pushed_at": "2024-06-01T12:00:00Z",
        "default_branch": "main",
        "visibility": "public",
        "license": {"spdx_id": "MIT"},
        "size": 2048,
        "private": False,
    },
    {
        "name": "ml-pipeline",
        "full_name": "testuser/ml-pipeline",
        "description": "Production ML serving",
        "html_url": "https://github.com/testuser/ml-pipeline",
        "language": "Python",
        "topics": ["ml", "production"],
        "stargazers_count": 8,
        "forks_count": 1,
        "fork": False,
        "created_at": "2023-06-01T00:00:00Z",
        "updated_at": "2024-05-15T00:00:00Z",
        "pushed_at": "2024-05-15T10:00:00Z",
        "default_branch": "main",
        "visibility": "private",
        "license": "Apache-2.0",
        "size": 1024,
        "private": True,
    },
]

_ISSUE_DATA: list[dict] = [
    {
        "title": "Add FTS5 support",
        "repository_url": "https://api.github.com/repos/testuser/career-os",
        "html_url": "https://github.com/testuser/career-os/issues/1",
        "state": "closed",
        "created_at": "2024-02-01T00:00:00Z",
        "closed_at": "2024-02-15T00:00:00Z",
        "body": "We need full-text search.",
        "labels": [{"name": "enhancement"}, {"name": "search"}],
    },
]

_PR_DATA: list[dict] = [
    {
        "title": "Implement briefing engine",
        "repository_url": "https://api.github.com/repos/testuser/career-os",
        "html_url": "https://github.com/testuser/career-os/pull/5",
        "state": "merged",
        "created_at": "2024-03-01T00:00:00Z",
        "merged_at": "2024-03-05T00:00:00Z",
        "body": "Adds relevance scoring and brief generation.",
        "labels": [{"name": "feature"}],
    },
]

_STARS_DATA: list[dict] = [
    {"full_name": "python/cpython"},
    {"full_name": "tiangolo/typer"},
    {"full_name": "astral-sh/ruff"},
]

_ORGS_DATA: list[dict] = [
    {"login": "acme-eng", "name": "Acme Corp Engineering"},
]


# ---------------------------------------------------------------------------
# Fixtures — synthetic archive builders
# ---------------------------------------------------------------------------


def _build_export_data() -> dict[str, bytes]:
    """Return filename → JSON bytes for a complete synthetic export."""
    return {
        "user.json": json.dumps(_USER_DATA).encode(),
        "repositories.json": json.dumps(_REPO_DATA).encode(),
        "issues.json": json.dumps(_ISSUE_DATA).encode(),
        "pull_requests.json": json.dumps(_PR_DATA).encode(),
        "stars.json": json.dumps(_STARS_DATA).encode(),
        "organizations.json": json.dumps(_ORGS_DATA).encode(),
    }


@pytest.fixture()
def github_export_tar(tmp_path: Path) -> Path:
    """Create a minimal tar.gz with user.json, repos, issues, PRs, stars."""
    tar_path = tmp_path / "github-export.tar.gz"
    with tarfile.open(str(tar_path), "w:gz") as tf:
        for name, content in _build_export_data().items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return tar_path


@pytest.fixture()
def github_export_zip(tmp_path: Path) -> Path:
    """Create a minimal ZIP with user.json, repos, issues, PRs, stars."""
    zip_path = tmp_path / "github-export.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in _build_export_data().items():
            zf.writestr(name, content)
    return zip_path


@pytest.fixture()
def github_export_nested_tar(tmp_path: Path) -> Path:
    """Tar.gz with files nested under a subdirectory."""
    tar_path = tmp_path / "github-nested.tar.gz"
    with tarfile.open(str(tar_path), "w:gz") as tf:
        for name, content in _build_export_data().items():
            info = tarfile.TarInfo(name=f"github-data-export/{name}")
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return tar_path


@pytest.fixture()
def github_export_nested_zip(tmp_path: Path) -> Path:
    """ZIP with files nested under a subdirectory."""
    zip_path = tmp_path / "github-nested.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in _build_export_data().items():
            zf.writestr(f"github-data-export/{name}", content)
    return zip_path


@pytest.fixture()
def github_export_partial(tmp_path: Path) -> Path:
    """Tar.gz with only user.json and stars — no repos, issues, or PRs."""
    tar_path = tmp_path / "github-partial.tar.gz"
    with tarfile.open(str(tar_path), "w:gz") as tf:
        for name in ("user.json", "stars.json"):
            content = _build_export_data()[name]
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return tar_path


@pytest.fixture()
def github_export_empty(tmp_path: Path) -> Path:
    """An empty tar.gz archive — no JSON files at all."""
    tar_path = tmp_path / "github-empty.tar.gz"
    with tarfile.open(str(tar_path), "w:gz"):
        pass  # empty archive
    return tar_path


@pytest.fixture()
def github_export_dir_repos(tmp_path: Path) -> Path:
    """Tar.gz with repos as individual JSON files in repositories/ dir."""
    tar_path = tmp_path / "github-dir-repos.tar.gz"
    with tarfile.open(str(tar_path), "w:gz") as tf:
        # user.json at top level
        user_bytes = json.dumps(_USER_DATA).encode()
        info = tarfile.TarInfo(name="user.json")
        info.size = len(user_bytes)
        tf.addfile(info, io.BytesIO(user_bytes))

        # Each repo as a separate file in repositories/
        for repo in _REPO_DATA:
            repo_bytes = json.dumps(repo).encode()
            info = tarfile.TarInfo(name=f"repositories/{repo['name']}.json")
            info.size = len(repo_bytes)
            tf.addfile(info, io.BytesIO(repo_bytes))

        # Issues as individual files in issue_events/
        for i, issue in enumerate(_ISSUE_DATA):
            issue_bytes = json.dumps(issue).encode()
            info = tarfile.TarInfo(name=f"issue_events/event_{i}.json")
            info.size = len(issue_bytes)
            tf.addfile(info, io.BytesIO(issue_bytes))

        # PRs as individual files in pull_requests/
        for i, pr in enumerate(_PR_DATA):
            pr_bytes = json.dumps(pr).encode()
            info = tarfile.TarInfo(name=f"pull_requests/pr_{i}.json")
            info.size = len(pr_bytes)
            tf.addfile(info, io.BytesIO(pr_bytes))

        # Stars
        stars_bytes = json.dumps(_STARS_DATA).encode()
        info = tarfile.TarInfo(name="stars.json")
        info.size = len(stars_bytes)
        tf.addfile(info, io.BytesIO(stars_bytes))
    return tar_path


@pytest.fixture()
def github_export_user_list(tmp_path: Path) -> Path:
    """Tar.gz where user.json contains a list instead of a dict."""
    tar_path = tmp_path / "github-user-list.tar.gz"
    with tarfile.open(str(tar_path), "w:gz") as tf:
        user_bytes = json.dumps([_USER_DATA]).encode()
        info = tarfile.TarInfo(name="user.json")
        info.size = len(user_bytes)
        tf.addfile(info, io.BytesIO(user_bytes))
    return tar_path


# ---------------------------------------------------------------------------
# Tests — tar.gz format
# ---------------------------------------------------------------------------


class TestTarGzFormat:
    """Parse from tar.gz archives."""

    def test_parses_tar_gz(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert isinstance(profile, GitHubProfile)
        assert profile.username == "testuser"

    def test_profile_fields(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert profile.name == "Test User"
        assert profile.bio == "Data scientist and ML engineer"
        assert profile.company == "Acme Corp"
        assert profile.location == "Chicago, IL"
        assert profile.blog == "https://example.com"
        assert profile.twitter == "testuser"
        assert profile.public_repos == 42
        assert profile.followers == 100
        assert profile.following == 50
        assert profile.created_at == "2015-03-15T00:00:00Z"

    def test_repos(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert len(profile.repos) == 2
        repo = profile.repos[0]
        assert repo.name == "career-os"
        assert repo.full_name == "testuser/career-os"
        assert repo.description == "Local-first career knowledge base"
        assert repo.language == "Python"
        assert repo.topics == ["career", "python", "cli"]
        assert repo.stars == 15
        assert repo.forks == 3
        assert repo.is_fork is False
        assert repo.visibility == "public"
        assert repo.license == "MIT"
        assert repo.size_kb == 2048
        assert repo.has_local_clone is False
        assert repo.languages == {}

    def test_contributions(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert len(profile.contributions) == 2

        issues = [c for c in profile.contributions if c.type == "issue"]
        prs = [c for c in profile.contributions if c.type == "pull_request"]
        assert len(issues) == 1
        assert len(prs) == 1

        issue = issues[0]
        assert issue.title == "Add FTS5 support"
        assert issue.repo == "testuser/career-os"
        assert issue.state == "closed"
        assert issue.labels == ["enhancement", "search"]

        pr = prs[0]
        assert pr.title == "Implement briefing engine"
        assert pr.repo == "testuser/career-os"

    def test_stars(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert len(profile.starred_repos) == 3
        assert "python/cpython" in profile.starred_repos
        assert "tiangolo/typer" in profile.starred_repos
        assert "astral-sh/ruff" in profile.starred_repos

    def test_commits_empty(self, github_export_tar: Path) -> None:
        """Commits are not parsed from export — always empty."""
        profile = parse_github_export(github_export_tar)
        assert profile.commits == []

    def test_organizations_in_metadata(self, github_export_tar: Path) -> None:
        profile = parse_github_export(github_export_tar)
        assert "organizations" in profile.metadata


# ---------------------------------------------------------------------------
# Tests — ZIP format
# ---------------------------------------------------------------------------


class TestZipFormat:
    """Parse from ZIP archives."""

    def test_parses_zip(self, github_export_zip: Path) -> None:
        profile = parse_github_export(github_export_zip)
        assert isinstance(profile, GitHubProfile)
        assert profile.username == "testuser"

    def test_zip_profile_fields(self, github_export_zip: Path) -> None:
        profile = parse_github_export(github_export_zip)
        assert profile.name == "Test User"
        assert profile.location == "Chicago, IL"

    def test_zip_repos(self, github_export_zip: Path) -> None:
        profile = parse_github_export(github_export_zip)
        assert len(profile.repos) == 2

    def test_zip_contributions(self, github_export_zip: Path) -> None:
        profile = parse_github_export(github_export_zip)
        assert len(profile.contributions) == 2

    def test_zip_stars(self, github_export_zip: Path) -> None:
        profile = parse_github_export(github_export_zip)
        assert len(profile.starred_repos) == 3


# ---------------------------------------------------------------------------
# Tests — nested directory structures
# ---------------------------------------------------------------------------


class TestNestedStructure:
    """Archive with files under a subdirectory."""

    def test_nested_tar_gz(self, github_export_nested_tar: Path) -> None:
        profile = parse_github_export(github_export_nested_tar)
        assert profile.username == "testuser"
        assert len(profile.repos) == 2
        assert len(profile.starred_repos) == 3

    def test_nested_zip(self, github_export_nested_zip: Path) -> None:
        profile = parse_github_export(github_export_nested_zip)
        assert profile.username == "testuser"
        assert len(profile.repos) == 2
        assert len(profile.contributions) == 2


# ---------------------------------------------------------------------------
# Tests — directory-based repository metadata
# ---------------------------------------------------------------------------


class TestDirectoryRepos:
    """Repos as individual JSON files in repositories/ directory."""

    def test_parses_dir_repos(self, github_export_dir_repos: Path) -> None:
        profile = parse_github_export(github_export_dir_repos)
        assert len(profile.repos) == 2
        names = {r.name for r in profile.repos}
        assert "career-os" in names
        assert "ml-pipeline" in names

    def test_parses_dir_issues(self, github_export_dir_repos: Path) -> None:
        profile = parse_github_export(github_export_dir_repos)
        issues = [c for c in profile.contributions if c.type == "issue"]
        assert len(issues) == 1

    def test_parses_dir_prs(self, github_export_dir_repos: Path) -> None:
        profile = parse_github_export(github_export_dir_repos)
        prs = [c for c in profile.contributions if c.type == "pull_request"]
        assert len(prs) == 1


# ---------------------------------------------------------------------------
# Tests — graceful handling of missing / partial data
# ---------------------------------------------------------------------------


class TestGracefulHandling:
    """Missing files produce empty data, not crashes."""

    def test_partial_export(self, github_export_partial: Path) -> None:
        profile = parse_github_export(github_export_partial)
        assert profile.username == "testuser"
        assert profile.repos == []
        assert profile.contributions == []
        assert len(profile.starred_repos) == 3

    def test_empty_archive(self, github_export_empty: Path) -> None:
        profile = parse_github_export(github_export_empty)
        assert profile.username == ""
        assert profile.repos == []
        assert profile.commits == []
        assert profile.contributions == []
        assert profile.starred_repos == []

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            parse_github_export(tmp_path / "nonexistent.tar.gz")

    def test_invalid_archive_raises(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "not-an-archive.txt"
        bad_file.write_text("this is not an archive")
        with pytest.raises(ValueError, match="Unsupported archive format"):
            parse_github_export(bad_file)

    def test_user_json_as_list(self, github_export_user_list: Path) -> None:
        """user.json containing a list instead of a dict."""
        profile = parse_github_export(github_export_user_list)
        assert profile.username == "testuser"


# ---------------------------------------------------------------------------
# Tests — unit tests for internal parsers
# ---------------------------------------------------------------------------


class TestParseProfile:
    """Unit tests for _parse_profile."""

    def test_empty_dict(self) -> None:
        result = _parse_profile({})
        assert result["username"] == ""
        assert result["name"] == ""

    def test_full_profile(self) -> None:
        result = _parse_profile(_USER_DATA)
        assert result["username"] == "testuser"
        assert result["name"] == "Test User"
        assert result["public_repos"] == 42

    def test_nested_user_key(self) -> None:
        result = _parse_profile({"user": _USER_DATA})
        assert result["username"] == "testuser"

    def test_none_values(self) -> None:
        data = {"login": "test", "bio": None, "company": None}
        result = _parse_profile(data)
        assert result["username"] == "test"
        assert result["bio"] == ""
        assert result["company"] == ""


class TestParseRepositories:
    """Unit tests for _parse_repositories."""

    def test_empty_list(self) -> None:
        assert _parse_repositories([]) == []

    def test_parses_repos(self) -> None:
        repos = _parse_repositories(_REPO_DATA)
        assert len(repos) == 2
        assert repos[0].name == "career-os"
        assert repos[1].visibility == "private"

    def test_skips_nameless(self) -> None:
        repos = _parse_repositories([{"description": "no name"}])
        assert repos == []

    def test_derives_full_name(self) -> None:
        """Derives full_name from owner.login when not provided."""
        repos = _parse_repositories(
            [{"name": "myrepo", "owner": {"login": "testuser"}}]
        )
        assert repos[0].full_name == "testuser/myrepo"

    def test_visibility_from_private_bool(self) -> None:
        """Falls back to private boolean when visibility is absent."""
        repos = _parse_repositories([{"name": "secret", "private": True}])
        assert repos[0].visibility == "private"

    def test_license_as_string(self) -> None:
        repos = _parse_repositories([{"name": "proj", "license": "MIT"}])
        assert repos[0].license == "MIT"

    def test_has_local_clone_false(self) -> None:
        repos = _parse_repositories(_REPO_DATA)
        for repo in repos:
            assert repo.has_local_clone is False
            assert repo.languages == {}


class TestParseContributions:
    """Unit tests for _parse_contributions."""

    def test_empty(self) -> None:
        assert _parse_contributions([], []) == []

    def test_issues_and_prs(self) -> None:
        contribs = _parse_contributions(_ISSUE_DATA, _PR_DATA)
        assert len(contribs) == 2
        assert contribs[0].type == "issue"
        assert contribs[1].type == "pull_request"

    def test_label_as_string(self) -> None:
        """Labels provided as plain strings instead of dicts."""
        issues = [
            {
                "title": "Bug",
                "labels": ["bug", "critical"],
                "state": "open",
            }
        ]
        contribs = _parse_contributions(issues, [])
        assert contribs[0].labels == ["bug", "critical"]

    def test_pr_closed_at_from_merged_at(self) -> None:
        """Falls back to merged_at when closed_at is absent."""
        prs = [
            {
                "title": "Fix",
                "state": "merged",
                "merged_at": "2024-01-01T00:00:00Z",
            }
        ]
        contribs = _parse_contributions([], prs)
        assert contribs[0].closed_at == "2024-01-01T00:00:00Z"


class TestParseStars:
    """Unit tests for _parse_stars."""

    def test_none(self) -> None:
        assert _parse_stars(None) == []

    def test_list_of_dicts(self) -> None:
        result = _parse_stars(_STARS_DATA)
        assert "python/cpython" in result

    def test_list_of_strings(self) -> None:
        result = _parse_stars(["a/b", "c/d"])
        assert result == ["a/b", "c/d"]

    def test_wrapped_dict(self) -> None:
        result = _parse_stars({"stars": [{"full_name": "org/repo"}]})
        assert result == ["org/repo"]


class TestExtractRepoFromUrl:
    """Unit tests for _extract_repo_from_url."""

    def test_api_url(self) -> None:
        url = "https://api.github.com/repos/octocat/Hello-World"
        assert _extract_repo_from_url(url) == "octocat/Hello-World"

    def test_html_url(self) -> None:
        url = "https://github.com/octocat/Hello-World/issues/1"
        assert _extract_repo_from_url(url) == "octocat/Hello-World"

    def test_empty(self) -> None:
        assert _extract_repo_from_url("") == ""

    def test_no_match(self) -> None:
        assert _extract_repo_from_url("https://example.com") == ""
