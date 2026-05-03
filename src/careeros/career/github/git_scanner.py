"""Local git repository scanning via git log.

Extracts commit history, file change stats, and language usage from
local git clones. Zero API calls, zero rate limits — all data comes
from ``git log`` subprocess calls.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from .models import GitHubCommit

logger = logging.getLogger(__name__)

EXT_TO_LANG: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".rb": "Ruby",
    ".cpp": "C++",
    ".c": "C",
    ".sql": "SQL",
    ".sh": "Shell",
    ".html": "HTML",
    ".css": "CSS",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".dockerfile": "Docker",
    ".tf": "Terraform",
}


def _infer_languages(file_paths: list[str]) -> list[str]:
    """Infer programming languages from file extensions."""
    langs: set[str] = set()
    for fp in file_paths:
        ext = Path(fp).suffix.lower()
        if ext in EXT_TO_LANG:
            langs.add(EXT_TO_LANG[ext])
        elif Path(fp).name.lower() == "dockerfile":
            langs.add("Docker")
    return sorted(langs)


def discover_local_repos(
    repo_names: list[str],
    search_dirs: list[Path],
) -> dict[str, Path]:
    """Match known repo names to local git directories.

    Returns ``{repo_name: local_path}`` for repos found on disk.

    Search strategy (per search dir):
      1. Direct match: ``search_dir/{repo_name}/.git`` exists
      2. Case-insensitive match against immediate children
      3. Nested match: ``search_dir/{subdir}/{repo_name}/.git``
    """
    found: dict[str, Path] = {}

    for repo_name in repo_names:
        if repo_name in found:
            continue
        for search_dir in search_dirs:
            search_dir = search_dir.expanduser().resolve()
            if not search_dir.is_dir():
                continue

            # 1. Direct match
            candidate = search_dir / repo_name
            if (candidate / ".git").is_dir():
                found[repo_name] = candidate
                break

            # 2. Case-insensitive match among immediate children
            lower_name = repo_name.lower()
            matched = False
            for child in search_dir.iterdir():
                if (
                    child.is_dir()
                    and child.name.lower() == lower_name
                    and (child / ".git").is_dir()
                ):
                    found[repo_name] = child
                    matched = True
                    break
            if matched:
                break

            # 3. Nested match: search_dir/{subdir}/{repo_name}/.git
            for subdir in search_dir.iterdir():
                if not subdir.is_dir():
                    continue
                nested = subdir / repo_name
                if (nested / ".git").is_dir():
                    found[repo_name] = nested
                    matched = True
                    break
                # Case-insensitive nested
                for nested_child in subdir.iterdir():
                    if (
                        nested_child.is_dir()
                        and nested_child.name.lower() == lower_name
                        and (nested_child / ".git").is_dir()
                    ):
                        found[repo_name] = nested_child
                        matched = True
                        break
                if matched:
                    break
            if matched:
                break

    return found


def _parse_numstat_line(line: str) -> tuple[int, int, str]:
    """Parse a single --numstat line into (additions, deletions, path).

    Binary files show ``-\\t-\\tpath`` — we return (0, 0, path) for those.
    """
    parts = line.split("\t", 2)
    if len(parts) != 3:
        return 0, 0, ""
    add_str, del_str, path = parts
    try:
        additions = int(add_str)
    except ValueError:
        additions = 0
    try:
        deletions = int(del_str)
    except ValueError:
        deletions = 0
    return additions, deletions, path


def scan_repo_commits(
    repo_path: Path,
    username: str,
    max_commits: int = 500,
    since: str | None = None,
) -> list[GitHubCommit]:
    """Run ``git log`` on a local repo and parse output into GitHubCommit list.

    Filters to commits by *username* (matches ``--author``).
    All returned commits have ``source="git_log"``.
    """
    repo_path = repo_path.resolve()
    repo_name = repo_path.name

    cmd: list[str] = [
        "git",
        "log",
        f"--author={username}",
        "--format=%H%x00%aI%x00%s",
        "--numstat",
        f"--max-count={max_commits}",
    ]
    if since:
        cmd.append(f"--since={since}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=repo_path,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        logger.warning("git log failed for %s: %s", repo_path, exc)
        return []

    if result.returncode != 0:
        logger.warning(
            "git log returned %d for %s: %s",
            result.returncode,
            repo_path,
            result.stderr.strip(),
        )
        return []

    return _parse_git_log_output(result.stdout, repo_name)


def _parse_git_log_output(output: str, repo_name: str) -> list[GitHubCommit]:
    """Parse combined ``--format`` + ``--numstat`` output into commits."""
    commits: list[GitHubCommit] = []

    # Split into lines and walk through them
    lines = output.strip().split("\n") if output.strip() else []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        # Try to parse as a commit header (contains null bytes)
        if "\x00" in line:
            parts = line.split("\x00", 2)
            if len(parts) < 3:
                i += 1
                continue
            sha, author_date, message = parts[0], parts[1], parts[2]
            i += 1

            # Skip blank line between header and numstat
            if i < len(lines) and lines[i].strip() == "":
                i += 1

            # Collect numstat lines
            total_add = 0
            total_del = 0
            file_paths: list[str] = []
            while i < len(lines) and lines[i].strip() != "":
                if "\x00" in lines[i]:
                    break  # next commit header
                add, delete, path = _parse_numstat_line(lines[i])
                total_add += add
                total_del += delete
                if path:
                    file_paths.append(path)
                i += 1

            languages = _infer_languages(file_paths)

            commits.append(
                GitHubCommit(
                    sha=sha,
                    repo=repo_name,
                    message=message,
                    author_date=author_date,
                    files_changed=len(file_paths),
                    additions=total_add,
                    deletions=total_del,
                    languages=languages,
                    source="git_log",
                )
            )
        else:
            i += 1

    return commits


def scan_all_repos(
    repos: dict[str, Path],
    username: str,
    max_per_repo: int = 500,
    since: str | None = None,
) -> list[GitHubCommit]:
    """Scan all discovered repos. Returns combined commit list."""
    all_commits: list[GitHubCommit] = []
    for repo_name, repo_path in repos.items():
        logger.info("Scanning %s at %s", repo_name, repo_path)
        commits = scan_repo_commits(
            repo_path,
            username=username,
            max_commits=max_per_repo,
            since=since,
        )
        all_commits.extend(commits)
    return all_commits
