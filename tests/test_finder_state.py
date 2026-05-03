"""Tests for finder state persistence."""

from __future__ import annotations

from pathlib import Path

from careeros.career.finder.models import SearchRun
from careeros.career.finder.state import load_state, record_search_run, save_state


def test_load_state_returns_empty_when_missing(tmp_path: Path) -> None:
    state = load_state(tmp_path / "missing.json")
    assert state == {}


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    save_state({"foo": "bar"}, path)
    assert path.exists()
    state = load_state(path)
    assert state["foo"] == "bar"


def test_save_sets_permissions(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    save_state({"test": True}, path)
    mode = path.stat().st_mode & 0o777
    assert mode == 0o600


def test_record_search_run_creates_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    run = SearchRun(
        run_id="abc",
        sources_queried=["greenhouse"],
        total_found=10,
        total_relevant=5,
        total_saved=3,
        total_duplicates=2,
    )
    state = record_search_run(run, state_path=state_path)
    assert state["last_search_date"]
    assert state["last_sources"] == ["greenhouse"]
    assert state["last_found"] == 10
    assert state["last_saved"] == 3
    assert len(state["search_history"]) == 1


def test_record_search_run_appends_history(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"

    run1 = SearchRun(run_id="r1", sources_queried=["greenhouse"], total_saved=3)
    run2 = SearchRun(run_id="r2", sources_queried=["lever"], total_saved=5)

    record_search_run(run1, state_path=state_path)
    record_search_run(run2, state_path=state_path)

    state = load_state(state_path)
    assert len(state["search_history"]) == 2
    assert state["last_sources"] == ["lever"]
    assert state["last_saved"] == 5


def test_history_capped_at_20(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    for i in range(25):
        run = SearchRun(run_id=f"r{i}", total_found=i)
        record_search_run(run, state_path=state_path)

    state = load_state(state_path)
    assert len(state["search_history"]) == 20


def test_load_state_handles_corrupt_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("not json!", encoding="utf-8")
    assert load_state(path) == {}
