"""Lightweight import state tracking for GitHub integration."""

from __future__ import annotations

import contextlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STATE_PATH = Path.home() / ".careeros" / "career" / "github_state.json"


def _state_path() -> Path:
    override = os.environ.get("CAREEROS_GITHUB_STATE")
    return Path(override) if override else DEFAULT_STATE_PATH


def load_state(path: Path | None = None) -> dict[str, Any]:
    """Load import state from disk. Returns empty dict if missing."""
    target = path or _state_path()
    if not target.exists():
        return {}
    try:
        return json.loads(target.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state: dict[str, Any], path: Path | None = None) -> Path:
    """Write import state to disk with secure permissions."""
    target = path or _state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2), encoding="utf-8")
    with contextlib.suppress(PermissionError):
        target.chmod(0o600)
    return target


def record_import(
    export_path: str,
    repos_scanned: int,
    commits_parsed: int,
    files_written: int,
    *,
    etags: dict[str, str] | None = None,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Record an import event in the state file."""
    state = load_state(state_path)
    now = datetime.now(timezone.utc).isoformat()

    state["last_import_date"] = now
    state["last_export_path"] = export_path
    state["last_repos_scanned"] = repos_scanned
    state["last_commits_parsed"] = commits_parsed
    state["last_files_written"] = files_written

    if etags is not None:
        state["etags"] = etags

    history = state.setdefault("import_history", [])
    history.append(
        {
            "date": now,
            "export_path": export_path,
            "repos_scanned": repos_scanned,
            "commits_parsed": commits_parsed,
            "files_written": files_written,
        }
    )
    state["import_history"] = history[-10:]

    save_state(state, state_path)
    return state
