"""Tests for GitHub configuration loading."""

from __future__ import annotations

from pathlib import Path

from careeros.career.github.config import GithubConfig, load_config


class TestGithubConfig:
    def test_default_construction(self) -> None:
        config = GithubConfig()
        assert config.username == ""
        assert config.token_env == "GITHUB_TOKEN"
        assert config.export_path == ""
        assert config.repos_dirs == ["~/Git"]
        assert config.include_forks is False
        assert config.include_private is True
        assert config.max_commits_per_repo == 500

    def test_frozen(self) -> None:
        config = GithubConfig()
        try:
            config.username = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised FrozenInstanceError")
        except AttributeError:
            pass


class TestLoadConfig:
    def test_returns_defaults_when_missing(self, tmp_path: Path) -> None:
        config = load_config(tmp_path / "nonexistent.toml")
        assert config == GithubConfig()

    def test_loads_full_config(self, tmp_path: Path) -> None:
        toml_file = tmp_path / "github.toml"
        toml_file.write_text(
            '[github]\n'
            'username = "test.user"\n'
            'token_env = "MY_GH_TOKEN"\n'
            'export_path = "/tmp/export.tar.gz"\n'
            'repos_dirs = ["~/Git", "~/Projects"]\n'
            "include_forks = true\n"
            "include_private = false\n"
            "max_commits_per_repo = 200\n"
        )
        config = load_config(toml_file)
        assert config.username == "test.user"
        assert config.token_env == "MY_GH_TOKEN"
        assert config.export_path == "/tmp/export.tar.gz"
        assert config.repos_dirs == ["~/Git", "~/Projects"]
        assert config.include_forks is True
        assert config.include_private is False
        assert config.max_commits_per_repo == 200

    def test_partial_config(self, tmp_path: Path) -> None:
        toml_file = tmp_path / "github.toml"
        toml_file.write_text('[github]\nusername = "testuser"\n')
        config = load_config(toml_file)
        assert config.username == "testuser"
        assert config.token_env == "GITHUB_TOKEN"
        assert config.repos_dirs == ["~/Git"]

    def test_empty_file(self, tmp_path: Path) -> None:
        toml_file = tmp_path / "github.toml"
        toml_file.write_text("")
        config = load_config(toml_file)
        assert config == GithubConfig()

    def test_repos_dirs_string_coercion(self, tmp_path: Path) -> None:
        toml_file = tmp_path / "github.toml"
        toml_file.write_text('[github]\nrepos_dirs = "~/Git"\n')
        config = load_config(toml_file)
        assert config.repos_dirs == ["~/Git"]

    def test_env_override(self, tmp_path: Path, monkeypatch: object) -> None:
        toml_file = tmp_path / "custom.toml"
        toml_file.write_text('[github]\nusername = "envuser"\n')
        import os

        old = os.environ.get("CAREEROS_GITHUB_CONFIG")
        try:
            os.environ["CAREEROS_GITHUB_CONFIG"] = str(toml_file)
            from careeros.career.github.config import _config_path

            assert _config_path() == toml_file
        finally:
            if old is None:
                os.environ.pop("CAREEROS_GITHUB_CONFIG", None)
            else:
                os.environ["CAREEROS_GITHUB_CONFIG"] = old
