"""Tests for GitHub tech stack extraction and visualization."""

from __future__ import annotations

from pathlib import Path

from careeros.career.github.models import GitHubProfile, GitHubRepo, TechItem
from careeros.career.github.techstack import (
    TECH_CATEGORIES,
    _format_bytes,
    _recency_score,
    extract_tech_stack,
    render_techstack,
)

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _make_repo(
    name: str = "test-repo",
    language: str = "",
    languages: dict[str, int] | None = None,
    topics: list[str] | None = None,
    description: str = "",
    created_at: str = "2023-01-01T00:00:00Z",
    pushed_at: str = "2024-06-01T00:00:00Z",
) -> GitHubRepo:
    return GitHubRepo(
        name=name,
        full_name=f"user/{name}",
        language=language,
        languages=languages or {},
        topics=topics or [],
        description=description,
        created_at=created_at,
        pushed_at=pushed_at,
    )


def _make_profile(repos: list[GitHubRepo] | None = None) -> GitHubProfile:
    return GitHubProfile(
        username="testuser",
        name="Test User",
        repos=repos or [],
    )


# ---------------------------------------------------------------------------
# TechItem model
# ---------------------------------------------------------------------------


class TestTechItemModel:
    def test_construction(self) -> None:
        item = TechItem(
            name="Python",
            category="language",
            repos=["repo-a", "repo-b"],
            bytes_total=50000,
            first_used="2023-01-01",
            last_used="2024-06-01",
            frequency=2,
        )
        assert item.name == "Python"
        assert item.category == "language"
        assert len(item.repos) == 2
        assert item.bytes_total == 50000
        assert item.frequency == 2

    def test_defaults(self) -> None:
        item = TechItem(name="Go", category="language")
        assert item.repos == []
        assert item.bytes_total == 0
        assert item.first_used == ""
        assert item.last_used == ""
        assert item.frequency == 0

    def test_frozen(self) -> None:
        item = TechItem(name="Rust", category="language")
        try:
            item.name = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised FrozenInstanceError")
        except AttributeError:
            pass


# ---------------------------------------------------------------------------
# extract_tech_stack
# ---------------------------------------------------------------------------


class TestExtractTechStack:
    def test_languages_from_repo_stats(self) -> None:
        repo = _make_repo(
            name="ml-pipeline",
            languages={"Python": 50000, "SQL": 3000},
        )
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)

        names = {t.name for t in items}
        assert "Python" in names
        assert "SQL" in names

        python_item = next(t for t in items if t.name == "Python")
        assert python_item.category == "language"
        assert python_item.bytes_total == 50000
        assert python_item.frequency == 1
        assert "ml-pipeline" in python_item.repos

    def test_primary_language_fallback(self) -> None:
        """When languages dict is empty, use primary language field."""
        repo = _make_repo(name="small-project", language="Go")
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)

        names = {t.name for t in items}
        assert "Go" in names

    def test_topics_mapped_to_categories(self) -> None:
        repo = _make_repo(
            name="web-app",
            topics=["fastapi", "docker", "aws"],
        )
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)

        topic_items = {t.name.lower(): t for t in items}
        assert "fastapi" in topic_items
        assert topic_items["fastapi"].category == "framework"
        assert "docker" in topic_items
        assert topic_items["docker"].category == "tool"
        assert "aws" in topic_items
        assert topic_items["aws"].category == "platform"

    def test_description_scanning(self) -> None:
        repo = _make_repo(
            name="api-service",
            description="A FastAPI service backed by PostgreSQL",
        )
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)

        names = {t.name.lower() for t in items}
        assert "fastapi" in names
        assert "postgresql" in names

    def test_frequency_across_repos(self) -> None:
        repos = [
            _make_repo(name="repo-a", languages={"Python": 1000}),
            _make_repo(name="repo-b", languages={"Python": 2000}),
            _make_repo(name="repo-c", languages={"JavaScript": 500}),
        ]
        profile = _make_profile(repos=repos)
        items = extract_tech_stack(profile)

        python_item = next(t for t in items if t.name == "Python")
        assert python_item.frequency == 2
        assert python_item.bytes_total == 3000
        assert set(python_item.repos) == {"repo-a", "repo-b"}

    def test_first_last_used_dates(self) -> None:
        repos = [
            _make_repo(
                name="old-repo",
                languages={"Python": 100},
                created_at="2020-01-15T00:00:00Z",
                pushed_at="2021-06-01T00:00:00Z",
            ),
            _make_repo(
                name="new-repo",
                languages={"Python": 200},
                created_at="2023-03-01T00:00:00Z",
                pushed_at="2024-12-01T00:00:00Z",
            ),
        ]
        profile = _make_profile(repos=repos)
        items = extract_tech_stack(profile)

        python_item = next(t for t in items if t.name == "Python")
        assert python_item.first_used == "2020-01-15"
        assert python_item.last_used == "2024-12-01"

    def test_empty_repos_graceful(self) -> None:
        profile = _make_profile(repos=[])
        items = extract_tech_stack(profile)
        assert items == []

    def test_repo_with_no_languages(self) -> None:
        repo = _make_repo(name="docs-only")
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)
        assert items == []

    def test_sorted_by_frequency(self) -> None:
        repos = [
            _make_repo(name="r1", languages={"Python": 100}),
            _make_repo(name="r2", languages={"Python": 100}),
            _make_repo(name="r3", languages={"Python": 100}),
            _make_repo(name="r4", languages={"Go": 50}),
        ]
        profile = _make_profile(repos=repos)
        items = extract_tech_stack(profile)

        assert items[0].name == "Python"
        assert items[0].frequency == 3

    def test_unknown_topic_ignored(self) -> None:
        """Topics not in TECH_CATEGORIES are not extracted."""
        repo = _make_repo(
            name="random",
            topics=["some-unknown-topic", "another-unknown"],
        )
        profile = _make_profile(repos=[repo])
        items = extract_tech_stack(profile)
        names = {t.name.lower() for t in items}
        assert "some-unknown-topic" not in names
        assert "another-unknown" not in names


# ---------------------------------------------------------------------------
# TECH_CATEGORIES
# ---------------------------------------------------------------------------


class TestTechCategories:
    def test_known_entries_have_valid_categories(self) -> None:
        valid = {"language", "framework", "library", "tool", "platform"}
        for name, cat in TECH_CATEGORIES.items():
            assert cat in valid, f"{name} has invalid category: {cat}"

    def test_common_frameworks(self) -> None:
        for name in ("pytorch", "tensorflow", "react", "fastapi", "django"):
            assert TECH_CATEGORIES[name] == "framework"

    def test_common_tools(self) -> None:
        for name in ("docker", "postgresql", "redis"):
            assert TECH_CATEGORIES[name] == "tool"

    def test_common_platforms(self) -> None:
        for name in ("kubernetes", "aws", "azure", "gcp"):
            assert TECH_CATEGORIES[name] == "platform"


# ---------------------------------------------------------------------------
# render_techstack
# ---------------------------------------------------------------------------


class TestRenderTechstack:
    def test_produces_valid_html(self, tmp_path: Path) -> None:
        items = [
            TechItem(
                name="Python",
                category="language",
                repos=["repo-a"],
                bytes_total=50000,
                first_used="2023-01-01",
                last_used="2024-06-01",
                frequency=1,
            ),
            TechItem(
                name="FastAPI",
                category="framework",
                repos=["repo-a"],
                bytes_total=0,
                first_used="2023-01-01",
                last_used="2024-06-01",
                frequency=1,
            ),
        ]
        out_path = render_techstack(items, "testuser", tmp_path / "out.html")
        assert out_path.exists()
        html = out_path.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in html
        assert "testuser" in html
        assert "Python" in html
        assert "FastAPI" in html

    def test_self_contained_no_external_links(self, tmp_path: Path) -> None:
        items = [
            TechItem(
                name="Go",
                category="language",
                repos=["my-go-app"],
                frequency=1,
            ),
        ]
        out_path = render_techstack(items, "user", tmp_path / "stack.html")
        html = out_path.read_text(encoding="utf-8")
        # Should not have external CSS/JS links
        assert 'href="http' not in html
        assert 'src="http' not in html
        # Style should be inline
        assert "<style>" in html

    def test_categories_grouped(self, tmp_path: Path) -> None:
        items = [
            TechItem(name="Python", category="language", repos=["r"], frequency=1),
            TechItem(name="Docker", category="tool", repos=["r"], frequency=1),
            TechItem(name="AWS", category="platform", repos=["r"], frequency=1),
        ]
        out_path = render_techstack(items, "user", tmp_path / "stack.html")
        html = out_path.read_text(encoding="utf-8")
        assert "Languages" in html
        assert "Tools" in html
        assert "Platforms" in html

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        items = [
            TechItem(name="Rust", category="language", repos=["r"], frequency=1),
        ]
        nested = tmp_path / "a" / "b" / "techstack.html"
        out_path = render_techstack(items, "user", nested)
        assert out_path.exists()

    def test_empty_items_renders(self, tmp_path: Path) -> None:
        """Even with no items, render should produce a valid page."""
        out_path = render_techstack([], "user", tmp_path / "empty.html")
        assert out_path.exists()
        html = out_path.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in html


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_format_bytes(self) -> None:
        assert _format_bytes(0) == ""
        assert _format_bytes(500) == "500 B"
        assert _format_bytes(2048) == "2.0 KB"
        assert _format_bytes(1048576) == "1.0 MB"

    def test_recency_score_empty(self) -> None:
        assert _recency_score("") == 0.0

    def test_recency_score_recent(self) -> None:
        # A very recent date should score high
        score = _recency_score("2026-03-01")
        assert score > 0.8

    def test_recency_score_old(self) -> None:
        # A very old date should score low
        score = _recency_score("2020-01-01")
        assert score < 0.5
