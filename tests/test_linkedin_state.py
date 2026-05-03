"""Tests for LinkedIn import state tracking."""

from __future__ import annotations

from pathlib import Path

from careeros.career.linkedin.state import load_state, record_import, save_state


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


def test_record_import_creates_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    zip_path = tmp_path / "export.zip"

    state = record_import(zip_path, 12, state_path=state_path)

    assert state["last_import_date"]
    assert state["last_export_zip"] == str(zip_path)
    assert state["last_files_written"] == 12
    assert len(state["import_history"]) == 1


def test_record_import_appends_history(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"

    record_import(tmp_path / "first.zip", 5, state_path=state_path)
    record_import(tmp_path / "second.zip", 8, state_path=state_path)

    state = load_state(state_path)
    assert len(state["import_history"]) == 2
    assert state["last_export_zip"] == str(tmp_path / "second.zip")
    assert state["last_files_written"] == 8


def test_record_import_caps_history_at_10(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"

    for i in range(15):
        record_import(tmp_path / f"export-{i}.zip", i, state_path=state_path)

    state = load_state(state_path)
    assert len(state["import_history"]) == 10


def test_load_state_handles_corrupt_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("not json!", encoding="utf-8")
    assert load_state(path) == {}
