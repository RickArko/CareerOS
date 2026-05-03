"""Persistent state tracking for finder search runs."""

from __future__ import annotations

import contextlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from careeros.config import load as load_careeros_config

if TYPE_CHECKING:
    from .models import SearchRun


def _state_path() -> Path:
    override = os.environ.get("CAREEROS_FINDER_STATE")
    if override:
        return Path(override).expanduser()
    config = load_careeros_config()
    return config.finder.effective_state_path(config.workspace)


def load_state(path: Path | None = None) -> dict[str, Any]:
    """Load finder state from disk. Returns empty dict if missing."""
    target = path or _state_path()
    if not target.exists():
        return {}
    try:
        return json.loads(target.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state: dict[str, Any], path: Path | None = None) -> Path:
    """Write finder state to disk with secure permissions."""
    target = path or _state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2), encoding="utf-8")
    with contextlib.suppress(PermissionError):
        target.chmod(0o600)
    return target


def record_search_run(
    run: SearchRun,
    *,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Record a search run in the state file."""
    state = load_state(state_path)
    state["last_search_date"] = datetime.now(timezone.utc).isoformat()
    state["last_sources"] = run.sources_queried
    state["last_found"] = run.total_found
    state["last_saved"] = run.total_saved

    history = state.setdefault("search_history", [])
    history.append(
        {
            "run_id": run.run_id,
            "date": state["last_search_date"],
            "sources": run.sources_queried,
            "terms": run.query_terms[:10],
            "found": run.total_found,
            "relevant": run.total_relevant,
            "saved": run.total_saved,
            "duplicates": run.total_duplicates,
        }
    )
    # Keep last 20 runs.
    state["search_history"] = history[-20:]

    save_state(state, state_path)
    return state
