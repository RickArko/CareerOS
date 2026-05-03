"""Tests for GitHub state tracking."""

from __future__ import annotations

import json
import stat
from pathlib import Path

from careeros.career.github.state import load_state, record_import, save_state


class TestLoadState:
    def test_returns_empty_when_missing(self, tmp_path: Path) -> None:
        result = load_state(tmp_path / "nonexistent.json")
        assert result == {}

    def test_returns_empty_on_invalid_json(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not json{{{")
        result = load_state(bad_file)
        assert result == {}

    def test_loads_valid_state(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        state_file.write_text('{"last_import_date": "2026-01-01T00:00:00Z"}')
        result = load_state(state_file)
        assert result["last_import_date"] == "2026-01-01T00:00:00Z"


class TestSaveState:
    def test_writes_json(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        save_state({"key": "value"}, state_file)
        data = json.loads(state_file.read_text())
        assert data["key"] == "value"

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        state_file = tmp_path / "sub" / "dir" / "state.json"
        save_state({"ok": True}, state_file)
        assert state_file.exists()

    def test_secure_permissions(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        save_state({}, state_file)
        mode = state_file.stat().st_mode
        assert mode & stat.S_IRWXO == 0  # no other permissions
        assert mode & stat.S_IRWXG == 0  # no group permissions

    def test_roundtrip(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        original = {"etags": {"/repos": "abc123"}, "count": 42}
        save_state(original, state_file)
        loaded = load_state(state_file)
        assert loaded == original


class TestRecordImport:
    def test_records_import(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        result = record_import(
            export_path="/tmp/export.tar.gz",
            repos_scanned=10,
            commits_parsed=500,
            files_written=15,
            state_path=state_file,
        )
        assert result["last_export_path"] == "/tmp/export.tar.gz"
        assert result["last_repos_scanned"] == 10
        assert result["last_commits_parsed"] == 500
        assert result["last_files_written"] == 15
        assert "last_import_date" in result
        assert len(result["import_history"]) == 1

    def test_appends_history(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        for i in range(3):
            record_import(
                export_path=f"/tmp/export-{i}.tar.gz",
                repos_scanned=i,
                commits_parsed=i * 10,
                files_written=i * 2,
                state_path=state_file,
            )
        state = load_state(state_file)
        assert len(state["import_history"]) == 3

    def test_caps_history_at_10(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        for i in range(15):
            record_import(
                export_path=f"/tmp/export-{i}.tar.gz",
                repos_scanned=i,
                commits_parsed=0,
                files_written=0,
                state_path=state_file,
            )
        state = load_state(state_file)
        assert len(state["import_history"]) == 10
        assert state["import_history"][0]["export_path"] == "/tmp/export-5.tar.gz"

    def test_stores_etags(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        etags = {"/repos/user/ml": "etag-abc", "/repos/user/web": "etag-def"}
        result = record_import(
            export_path="/tmp/export.tar.gz",
            repos_scanned=2,
            commits_parsed=100,
            files_written=5,
            etags=etags,
            state_path=state_file,
        )
        assert result["etags"] == etags
        reloaded = load_state(state_file)
        assert reloaded["etags"] == etags

    def test_preserves_existing_etags_when_none(self, tmp_path: Path) -> None:
        state_file = tmp_path / "state.json"
        record_import(
            export_path="/tmp/e1.tar.gz",
            repos_scanned=1,
            commits_parsed=10,
            files_written=1,
            etags={"/repos": "old-etag"},
            state_path=state_file,
        )
        record_import(
            export_path="/tmp/e2.tar.gz",
            repos_scanned=2,
            commits_parsed=20,
            files_written=2,
            state_path=state_file,
        )
        state = load_state(state_file)
        assert state["etags"] == {"/repos": "old-etag"}
