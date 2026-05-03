"""Lightweight import state tracking for LinkedIn integration."""

from __future__ import annotations

import contextlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from careeros.config import load as load_careeros_config


def _state_path() -> Path:
    override = os.environ.get("CAREEROS_LINKEDIN_STATE")
    if override:
        return Path(override).expanduser()
    config = load_careeros_config()
    return config.linkedin.effective_state_path(config.workspace)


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
    zip_path: Path,
    files_written: int,
    *,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Record an import event in the state file."""
    state = load_state(state_path)
    state["last_import_date"] = datetime.now(timezone.utc).isoformat()
    state["last_export_zip"] = str(zip_path)
    state["last_files_written"] = files_written

    history = state.setdefault("import_history", [])
    history.append(
        {
            "date": state["last_import_date"],
            "zip": str(zip_path),
            "files_written": files_written,
        }
    )
    # Keep last 10 imports
    state["import_history"] = history[-10:]

    save_state(state, state_path)
    return state
