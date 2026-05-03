"""Tests for the GitHub CLI commands."""

from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from careeros.career.github.cli import app
from careeros.career.github.config import GithubConfig

runner = CliRunner()

# ---------------------------------------------------------------------------
# Synthetic export data
# ---------------------------------------------------------------------------

_USER_DATA: dict = {
    "login": "testuser",
    "name": "Test User",
    "bio": "A developer",
    "company": "TestCorp",
    "location": "NYC",
    "blog": "https://test.dev",
    "twitter_username": "",
    "public_repos": 10,
    "followers": 5,
    "following": 3,
    "created_at": "2020-01-01T00:00:00Z",
    "avatar_url": "",
}

_REPO_DATA: list[dict] = [
    {
        "name": "test-repo",
        "full_name": "testuser/test-repo",
        "description": "A test repository",
        "html_url": "https://github.com/testuser/test-repo",
        "language": "Python",
        "topics": ["testing"],
        "stargazers_count": 2,
        "forks_count": 0,
        "fork": False,
        "created_at": "2023-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z",
        "pushed_at": "2024-01-01T00:00:00Z",
        "default_branch": "main",
        "visibility": "public",
        "license": {"spdx_id": "MIT"},
        "size": 512,
        "private": False,
    },
]

_ISSUE_DATA: list[dict] = [
    {
        "title": "Test issue",
        "repository_url": "https://api.github.com/repos/testuser/test-repo",
        "html_url": "https://github.com/testuser/test-repo/issues/1",
        "state": "open",
        "created_at": "2024-01-15T00:00:00Z",
        "body": "Test body",
        "labels": [],
    },
]


def _build_export_archive(tmp_path: Path) -> Path:
    """Create a minimal tar.gz export for CLI testing."""
    tar_path = tmp_path / "github-export.tar.gz"
    files = {
        "user.json": json.dumps(_USER_DATA).encode(),
        "repositories.json": json.dumps(_REPO_DATA).encode(),
        "issues.json": json.dumps(_ISSUE_DATA).encode(),
        "pull_requests.json": json.dumps([]).encode(),
        "stars.json": json.dumps([]).encode(),
    }
    with tarfile.open(str(tar_path), "w:gz") as tf:
        for name, content in files.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return tar_path


# ---------------------------------------------------------------------------
# Tests — fetch command
# ---------------------------------------------------------------------------


class TestFetchCommand:
    """Test the github fetch CLI command."""

    def test_no_export_shows_help(self, tmp_path: Path) -> None:
        """Without export path, prints helpful message and exits 1."""
        with patch(
            "careeros.career.github.cli.load_config",
            return_value=GithubConfig(),
        ):
            result = runner.invoke(app, ["fetch", "--root", str(tmp_path / "db")])
        assert result.exit_code == 1
        assert "No GitHub data export found" in result.output

    def test_missing_export_file(self, tmp_path: Path) -> None:
        """Non-existent export file prints error."""
        fake_path = tmp_path / "nonexistent.tar.gz"
        with patch(
            "careeros.career.github.cli.load_config",
            return_value=GithubConfig(),
        ):
            result = runner.invoke(
                app,
                ["fetch", "--export-path", str(fake_path), "--root", str(tmp_path / "db")],
            )
        assert result.exit_code == 1
        assert "not found" in result.output

    def test_invalid_mode(self, tmp_path: Path) -> None:
        """Invalid mode value exits 1."""
        with patch(
            "careeros.career.github.cli.load_config",
            return_value=GithubConfig(),
        ):
            result = runner.invoke(
                app,
                ["fetch", "--mode", "bad", "--root", str(tmp_path / "db")],
            )
        assert result.exit_code == 1
        assert "Invalid mode" in result.output

    def test_fetch_writes_files(self, tmp_path: Path) -> None:
        """Full fetch with export writes markdown files."""
        export = _build_export_archive(tmp_path)
        db_root = tmp_path / "db"

        with (
            patch(
                "careeros.career.github.cli.load_config",
                return_value=GithubConfig(username="testuser"),
            ),
            patch(
                "careeros.career.github.cli.discover_local_repos",
                return_value={},
            ),
            patch(
                "careeros.career.github.cli.scan_all_repos",
                return_value=[],
            ),
            patch(
                "careeros.career.github.cli.load_state",
                return_value={},
            ),
            patch(
                "careeros.career.github.cli.record_import",
            ),
        ):
            result = runner.invoke(
                app,
                [
                    "fetch",
                    "--export-path", str(export),
                    "--root", str(db_root),
                    "--no-ingest",
                    "--no-enrich",
                ],
            )

        assert result.exit_code == 0, result.output
        assert "Done" in result.output

        # Profile doc written
        profile_path = db_root / "tester" / "github" / "profile.md"
        assert profile_path.exists()

        # Repo doc written
        repo_path = db_root / "tester" / "github" / "repos" / "test-repo.md"
        assert repo_path.exists()

        # Raw snapshot written
        raw_path = db_root / "tester" / "github" / "raw" / "export-snapshot.json"
        assert raw_path.exists()

    def test_fetch_skip_mode(self, tmp_path: Path) -> None:
        """Skip mode does not overwrite existing files."""
        export = _build_export_archive(tmp_path)
        db_root = tmp_path / "db"

        patches = {
            "careeros.career.github.cli.load_config": GithubConfig(username="testuser"),
            "careeros.career.github.cli.discover_local_repos": {},
            "careeros.career.github.cli.scan_all_repos": [],
            "careeros.career.github.cli.load_state": {},
        }

        def _run() -> object:
            with (
                patch(
                    "careeros.career.github.cli.load_config",
                    return_value=patches["careeros.career.github.cli.load_config"],
                ),
                patch(
                    "careeros.career.github.cli.discover_local_repos",
                    return_value=patches["careeros.career.github.cli.discover_local_repos"],
                ),
                patch(
                    "careeros.career.github.cli.scan_all_repos",
                    return_value=patches["careeros.career.github.cli.scan_all_repos"],
                ),
                patch(
                    "careeros.career.github.cli.load_state",
                    return_value=patches["careeros.career.github.cli.load_state"],
                ),
                patch("careeros.career.github.cli.record_import"),
            ):
                return runner.invoke(
                    app,
                    [
                        "fetch",
                        "--export-path", str(export),
                        "--root", str(db_root),
                        "--no-ingest",
                        "--no-enrich",
                    ],
                )

        # First run: writes files
        result1 = _run()
        assert result1.exit_code == 0

        # Second run: skip mode, no new files
        result2 = _run()
        assert result2.exit_code == 0
        assert "No new files written" in result2.output

    def test_fetch_from_config_export_path(self, tmp_path: Path) -> None:
        """Reads export_path from config when not passed as arg."""
        export = _build_export_archive(tmp_path)
        db_root = tmp_path / "db"

        config = GithubConfig(
            username="testuser",
            export_path=str(export),
        )

        with (
            patch(
                "careeros.career.github.cli.load_config",
                return_value=config,
            ),
            patch(
                "careeros.career.github.cli.discover_local_repos",
                return_value={},
            ),
            patch(
                "careeros.career.github.cli.scan_all_repos",
                return_value=[],
            ),
            patch(
                "careeros.career.github.cli.load_state",
                return_value={},
            ),
            patch("careeros.career.github.cli.record_import"),
        ):
            result = runner.invoke(
                app,
                [
                    "fetch",
                    "--root", str(db_root),
                    "--no-ingest",
                    "--no-enrich",
                ],
            )

        assert result.exit_code == 0, result.output
        assert "Done" in result.output


# ---------------------------------------------------------------------------
# Note: "recommend" was previously a placeholder. It is now fully
# implemented and tested in tests/test_github_recommend_cli.py.
# ---------------------------------------------------------------------------
