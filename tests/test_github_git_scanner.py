"""Tests for the local git scanner.

All tests create real temporary git repos using subprocess git commands —
no mocking of git internals.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from careeros.career.github.git_scanner import (
    EXT_TO_LANG,
    _infer_languages,
    _parse_git_log_output,
    discover_local_repos,
    scan_all_repos,
    scan_repo_commits,
)

# ── helpers ───────────────────────────────────────────────────────────────────


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a git command inside *repo*."""
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def _init_repo(path: Path) -> Path:
    """``git init`` a fresh repository at *path*."""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init")
    _git(path, "config", "user.name", "Test User")
    _git(path, "config", "user.email", "test@example.com")
    return path


def _commit_file(
    repo: Path,
    filename: str,
    content: str,
    message: str,
    *,
    author_name: str = "Test User",
    author_email: str = "test@example.com",
    date: str | None = None,
) -> str:
    """Create/update a file, stage, and commit. Returns the SHA."""
    fpath = repo / filename
    fpath.parent.mkdir(parents=True, exist_ok=True)
    fpath.write_text(content)
    _git(repo, "add", filename)
    cmd = [
        "commit",
        "-m",
        message,
        f"--author={author_name} <{author_email}>",
    ]
    if date:
        cmd.extend(["--date", date])
        # Set both author and committer date so --since filtering works
        env = {**os.environ, "GIT_COMMITTER_DATE": date}
        subprocess.run(
            ["git", *cmd],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
    else:
        _git(repo, *cmd)
    result = _git(repo, "rev-parse", "HEAD")
    return result.stdout.strip()


# ── discover_local_repos ──────────────────────────────────────────────────────


class TestDiscoverLocalRepos:
    def test_direct_match(self, tmp_path: Path) -> None:
        _init_repo(tmp_path / "my-project")
        found = discover_local_repos(["my-project"], [tmp_path])
        assert "my-project" in found
        assert found["my-project"] == tmp_path / "my-project"

    def test_case_insensitive_match(self, tmp_path: Path) -> None:
        _init_repo(tmp_path / "MyProject")
        found = discover_local_repos(["myproject"], [tmp_path])
        assert "myproject" in found
        assert found["myproject"].name == "MyProject"

    def test_nested_match(self, tmp_path: Path) -> None:
        _init_repo(tmp_path / "org" / "my-project")
        found = discover_local_repos(["my-project"], [tmp_path])
        assert "my-project" in found
        assert found["my-project"] == tmp_path / "org" / "my-project"

    def test_nested_case_insensitive(self, tmp_path: Path) -> None:
        _init_repo(tmp_path / "org" / "MyProject")
        found = discover_local_repos(["myproject"], [tmp_path])
        assert "myproject" in found

    def test_not_found(self, tmp_path: Path) -> None:
        found = discover_local_repos(["nonexistent"], [tmp_path])
        assert found == {}

    def test_multiple_search_dirs(self, tmp_path: Path) -> None:
        dir_a = tmp_path / "a"
        dir_b = tmp_path / "b"
        _init_repo(dir_a / "repo-one")
        _init_repo(dir_b / "repo-two")
        found = discover_local_repos(["repo-one", "repo-two"], [dir_a, dir_b])
        assert "repo-one" in found
        assert "repo-two" in found

    def test_requires_dot_git(self, tmp_path: Path) -> None:
        """A plain directory without .git is not a repo."""
        (tmp_path / "not-a-repo").mkdir()
        found = discover_local_repos(["not-a-repo"], [tmp_path])
        assert found == {}

    def test_nonexistent_search_dir(self, tmp_path: Path) -> None:
        """Search dirs that don't exist are silently skipped."""
        found = discover_local_repos(["foo"], [tmp_path / "nope"])
        assert found == {}


# ── scan_repo_commits ─────────────────────────────────────────────────────────


class TestScanRepoCommits:
    def test_basic_commit_parsing(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "demo")
        sha = _commit_file(repo, "main.py", "print('hi')", "initial commit")

        commits = scan_repo_commits(repo, username="Test User")
        assert len(commits) >= 1
        c = commits[0]
        assert c.sha == sha
        assert c.repo == "demo"
        assert c.message == "initial commit"
        assert c.source == "git_log"
        assert c.files_changed == 1
        assert c.additions > 0

    def test_multiple_commits(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "multi")
        _commit_file(repo, "a.py", "a = 1", "first")
        _commit_file(repo, "b.js", "let b = 2;", "second")
        _commit_file(repo, "c.rs", "fn main() {}", "third")

        commits = scan_repo_commits(repo, username="Test User")
        assert len(commits) == 3
        # git log returns most-recent first
        assert commits[0].message == "third"
        assert commits[2].message == "first"

    def test_language_inference(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "langs")
        _commit_file(repo, "app.py", "x = 1", "python file")
        _commit_file(repo, "index.ts", "const x = 1;", "ts file")

        commits = scan_repo_commits(repo, username="Test User")
        py_commit = next(c for c in commits if c.message == "python file")
        ts_commit = next(c for c in commits if c.message == "ts file")
        assert "Python" in py_commit.languages
        assert "TypeScript" in ts_commit.languages

    def test_multi_file_commit(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "multifile")
        (repo / "main.py").write_text("x = 1\ny = 2\n")
        (repo / "style.css").write_text("body { color: red; }\n")
        (repo / "config.yaml").write_text("key: value\n")
        _git(repo, "add", ".")
        _git(
            repo,
            "commit",
            "-m",
            "multi-file change",
            "--author=Test User <test@example.com>",
        )

        commits = scan_repo_commits(repo, username="Test User")
        assert len(commits) == 1
        c = commits[0]
        assert c.files_changed == 3
        assert "Python" in c.languages
        assert "CSS" in c.languages
        assert "YAML" in c.languages

    def test_author_filter(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "authtest")
        _commit_file(
            repo,
            "mine.py",
            "x = 1",
            "my commit",
            author_name="Rick",
            author_email="rick@example.com",
        )
        _commit_file(
            repo,
            "theirs.py",
            "y = 2",
            "other commit",
            author_name="Other Person",
            author_email="other@example.com",
        )

        my_commits = scan_repo_commits(repo, username="Rick")
        assert len(my_commits) == 1
        assert my_commits[0].message == "my commit"

        other_commits = scan_repo_commits(repo, username="Other Person")
        assert len(other_commits) == 1
        assert other_commits[0].message == "other commit"

    def test_max_commits_limit(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "maxtest")
        for i in range(5):
            _commit_file(repo, f"f{i}.py", f"x = {i}", f"commit {i}")

        commits = scan_repo_commits(repo, username="Test User", max_commits=3)
        assert len(commits) == 3

    def test_since_filter(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "sincetest")
        _commit_file(
            repo,
            "old.py",
            "old",
            "old commit",
            date="2020-01-01T00:00:00",
        )
        _commit_file(
            repo,
            "new.py",
            "new",
            "new commit",
            date="2025-06-01T00:00:00",
        )

        commits = scan_repo_commits(repo, username="Test User", since="2024-01-01")
        assert len(commits) == 1
        assert commits[0].message == "new commit"

    def test_all_commits_have_git_log_source(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "srctest")
        _commit_file(repo, "a.py", "a", "one")
        _commit_file(repo, "b.py", "b", "two")

        commits = scan_repo_commits(repo, username="Test User")
        for c in commits:
            assert c.source == "git_log"

    def test_invalid_repo_path(self, tmp_path: Path) -> None:
        """Scanning a non-repo path returns empty list, no crash."""
        commits = scan_repo_commits(tmp_path / "nope", username="Test User")
        assert commits == []

    def test_file_stats_accuracy(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "stats")
        content = "line1\nline2\nline3\n"
        _commit_file(repo, "data.py", content, "add three lines")

        commits = scan_repo_commits(repo, username="Test User")
        assert len(commits) == 1
        assert commits[0].additions == 3
        assert commits[0].deletions == 0


# ── scan_all_repos ────────────────────────────────────────────────────────────


class TestScanAllRepos:
    def test_combines_commits_from_multiple_repos(self, tmp_path: Path) -> None:
        repo_a = _init_repo(tmp_path / "alpha")
        repo_b = _init_repo(tmp_path / "beta")
        _commit_file(repo_a, "a.py", "a", "alpha commit")
        _commit_file(repo_b, "b.py", "b", "beta commit")

        repos = {"alpha": repo_a, "beta": repo_b}
        commits = scan_all_repos(repos, username="Test User")
        assert len(commits) == 2
        repos_seen = {c.repo for c in commits}
        assert repos_seen == {"alpha", "beta"}

    def test_skips_bad_repo_without_crashing(self, tmp_path: Path) -> None:
        good = _init_repo(tmp_path / "good")
        _commit_file(good, "g.py", "g", "good commit")

        repos = {
            "good": good,
            "bad": tmp_path / "nonexistent",
        }
        commits = scan_all_repos(repos, username="Test User")
        assert len(commits) == 1
        assert commits[0].repo == "good"


# ── _infer_languages ──────────────────────────────────────────────────────────


class TestInferLanguages:
    def test_known_extensions(self) -> None:
        files = ["main.py", "app.ts", "query.sql"]
        langs = _infer_languages(files)
        assert "Python" in langs
        assert "TypeScript" in langs
        assert "SQL" in langs

    def test_unknown_extension_ignored(self) -> None:
        langs = _infer_languages(["readme.xyz", "data.bin"])
        assert langs == []

    def test_dockerfile_without_extension(self) -> None:
        langs = _infer_languages(["Dockerfile"])
        assert "Docker" in langs

    def test_deduplication(self) -> None:
        files = ["a.py", "b.py", "c.py"]
        langs = _infer_languages(files)
        assert langs.count("Python") == 1

    def test_yml_extension(self) -> None:
        langs = _infer_languages(["ci.yml"])
        assert "YAML" in langs


# ── _parse_git_log_output ─────────────────────────────────────────────────────


class TestParseGitLogOutput:
    def test_empty_output(self) -> None:
        assert _parse_git_log_output("", "repo") == []

    def test_single_commit(self) -> None:
        output = (
            "abc123\x002024-03-15T10:00:00-07:00\x00feat: add thing\n"
            "\n"
            "5\t2\tsrc/main.py\n"
        )
        commits = _parse_git_log_output(output, "myrepo")
        assert len(commits) == 1
        c = commits[0]
        assert c.sha == "abc123"
        assert c.repo == "myrepo"
        assert c.message == "feat: add thing"
        assert c.author_date == "2024-03-15T10:00:00-07:00"
        assert c.additions == 5
        assert c.deletions == 2
        assert c.files_changed == 1
        assert "Python" in c.languages
        assert c.source == "git_log"

    def test_multiple_commits(self) -> None:
        output = (
            "sha1\x002024-01-01T00:00:00Z\x00first\n"
            "\n"
            "1\t0\ta.py\n"
            "\n"
            "sha2\x002024-02-01T00:00:00Z\x00second\n"
            "\n"
            "2\t1\tb.js\n"
        )
        commits = _parse_git_log_output(output, "r")
        assert len(commits) == 2
        assert commits[0].sha == "sha1"
        assert commits[1].sha == "sha2"

    def test_ext_to_lang_dict_completeness(self) -> None:
        """Verify all documented extensions are present."""
        expected = {
            ".py",
            ".js",
            ".ts",
            ".go",
            ".rs",
            ".java",
            ".rb",
            ".cpp",
            ".c",
            ".sql",
            ".sh",
            ".html",
            ".css",
            ".yaml",
            ".yml",
            ".toml",
            ".dockerfile",
            ".tf",
        }
        assert expected == set(EXT_TO_LANG.keys())
