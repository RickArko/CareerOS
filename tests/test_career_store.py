"""Tests for the career SQLite catalog."""

from __future__ import annotations

from pathlib import Path

from careeros.career.models import CareerDocument
from careeros.career.store import CareerStore


def _doc(path: str, rel_path: str, title: str, kind: str, body: str) -> CareerDocument:
    return CareerDocument(
        path=path,
        rel_path=rel_path,
        title=title,
        kind=kind,
        source_type="markdown",
        body=body,
        sha256=f"sha-{title}",
        modified_at="2026-03-15T00:00:00+00:00",
    )


def test_store_ingest_and_search(tmp_path: Path) -> None:
    store = CareerStore(tmp_path / "career.db")
    store.ingest_documents(
        [
            _doc(
                "/tmp/profile.md",
                "db/<owner>/profile.md",
                "Rick Profile",
                "profile",
                "forecasting machine learning leadership",
            ),
            _doc(
                "/tmp/post.md",
                "db/jobs/Flock/post.md",
                "Flock Posting",
                "job_posting",
                "forecasting optimization python sql",
            ),
        ]
    )

    results = store.search_documents("forecasting", limit=5)
    stats = store.stats()
    store.close()

    assert len(results) == 2
    assert stats["documents"] == 2
    assert stats["kinds"] >= 2


def test_store_get_document_by_relative_path(tmp_path: Path) -> None:
    store = CareerStore(tmp_path / "career.db")
    record = _doc(
        "/tmp/acme.md",
        "db/<owner>/experience/acme.md",
        "Acme Corp Experience",
        "experience",
        "built global forecasting services",
    )
    store.upsert_document(record)

    fetched = store.get_document("db/<owner>/experience/acme.md")
    store.close()

    assert fetched is not None
    assert fetched["title"] == "Acme Corp Experience"


def test_ingest_prunes_stale_documents(tmp_path: Path) -> None:
    store = CareerStore(tmp_path / "career.db")
    first = _doc(
        "/tmp/first.md",
        "db/<owner>/profile.md",
        "First",
        "profile",
        "first body",
    )
    second = _doc(
        "/tmp/second.md",
        "db/<owner>/accomplishments/second.md",
        "Second",
        "accomplishment",
        "second body",
    )
    store.ingest_documents([first, second])
    store.ingest_documents([first])

    results = store.list_documents(limit=10)
    store.close()

    assert len(results) == 1
    assert results[0]["title"] == "First"
