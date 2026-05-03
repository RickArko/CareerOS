"""Tests for profile query extraction."""

from __future__ import annotations

from pathlib import Path

from careeros.career.finder.profile import build_profile_query
from careeros.career.models import CareerDocument
from careeros.career.store import CareerStore


def _make_doc(
    tmp_path: Path,
    *,
    name: str,
    kind: str,
    body: str = "",
    company: str = "",
    role: str = "",
    tags: list[str] | None = None,
) -> CareerDocument:
    rel = f"db/{name}.md"
    return CareerDocument(
        path=str(tmp_path / rel),
        rel_path=rel,
        title=name,
        kind=kind,
        source_type="markdown",
        company=company,
        role=role,
        tags=tags or [],
        body=body,
        sha256="abc",
        modified_at="2026-01-01T00:00:00+00:00",
    )


def test_extracts_keywords_from_profile(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    store.upsert_document(
        _make_doc(
            tmp_path,
            name="profile",
            kind="profile",
            body="Expert in python kubernetes docker cloud infrastructure",
        )
    )
    profile = build_profile_query(store)
    assert len(profile.terms) > 0
    assert "python" in profile.terms or "kubernetes" in profile.terms
    store.close()


def test_extracts_titles_from_experience(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    store.upsert_document(
        _make_doc(
            tmp_path,
            name="exp1",
            kind="experience",
            role="Senior Engineer",
            body="Led engineering team",
        )
    )
    store.upsert_document(
        _make_doc(
            tmp_path,
            name="exp2",
            kind="experience",
            role="Staff Engineer",
            body="Architecture and design",
        )
    )
    profile = build_profile_query(store)
    assert "Senior Engineer" in profile.titles
    assert "Staff Engineer" in profile.titles
    store.close()


def test_extracts_skills(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    store.upsert_document(
        _make_doc(
            tmp_path, name="python-skill", kind="skill", body="Python programming"
        )
    )
    store.upsert_document(
        _make_doc(
            tmp_path, name="docker-skill", kind="skill", body="Container orchestration"
        )
    )
    profile = build_profile_query(store)
    assert len(profile.skills) == 2
    store.close()


def test_extracts_companies_from_job_postings(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    store.upsert_document(
        _make_doc(
            tmp_path,
            name="job1",
            kind="job_posting",
            company="Acme Corp",
            body="posting",
        )
    )
    profile = build_profile_query(store)
    assert "Acme Corp" in profile.companies
    store.close()


def test_extra_terms_appended(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    store.upsert_document(
        _make_doc(tmp_path, name="p", kind="profile", body="engineering leadership")
    )
    profile = build_profile_query(store, extra_terms=["rust", "wasm"])
    assert "rust" in profile.terms
    assert "wasm" in profile.terms
    store.close()


def test_empty_store_returns_empty_profile(tmp_path: Path) -> None:
    store = CareerStore(path=tmp_path / "career.db")
    profile = build_profile_query(store)
    assert profile.terms == []
    assert profile.titles == []
    assert profile.skills == []
    assert profile.companies == []
    store.close()
