"""SQLite-backed catalog for career documents."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, Any

from careeros.config import load as load_careeros_config

if TYPE_CHECKING:
    from .models import CareerDocument


def _default_db_path() -> Path:
    """Resolve the catalog DB path from config."""

    return load_careeros_config().workspace.effective_catalog_db


SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    path         TEXT PRIMARY KEY,
    rel_path     TEXT NOT NULL,
    title        TEXT NOT NULL,
    kind         TEXT NOT NULL,
    source_type  TEXT NOT NULL,
    company      TEXT NOT NULL DEFAULT '',
    role         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT '',
    tags         TEXT NOT NULL DEFAULT '[]',
    metadata     TEXT NOT NULL DEFAULT '{}',
    body         TEXT NOT NULL DEFAULT '',
    sha256       TEXT NOT NULL,
    modified_at  TEXT NOT NULL,
    indexed_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_kind ON documents(kind);
CREATE INDEX IF NOT EXISTS idx_documents_company ON documents(company);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);

CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    title, body, company, role, tags,
    content='documents',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
    INSERT INTO documents_fts(rowid, title, body, company, role, tags)
    VALUES (new.rowid, new.title, new.body, new.company, new.role, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, title, body, company, role, tags)
    VALUES ('delete', old.rowid, old.title, old.body, old.company, old.role, old.tags);
END;

CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, title, body, company, role, tags)
    VALUES ('delete', old.rowid, old.title, old.body, old.company, old.role, old.tags);
    INSERT INTO documents_fts(rowid, title, body, company, role, tags)
    VALUES (new.rowid, new.title, new.body, new.company, new.role, new.tags);
END;
"""


class CareerStore:
    """Store and query indexed career documents."""

    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            override = os.environ.get("CAREEROS_CATALOG_DB")
            path = Path(override) if override else _default_db_path()

        path = path.expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(PermissionError):
            path.parent.chmod(0o700)

        self._path = path
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

        with contextlib.suppress(PermissionError):
            path.chmod(0o600)

    def _init_schema(self) -> None:
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def upsert_document(self, document: CareerDocument) -> str:
        """Insert or replace one document."""

        self._conn.execute(
            """
            INSERT INTO documents
                (path, rel_path, title, kind, source_type, company, role,
                 status, tags, metadata, body, sha256, modified_at, indexed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                rel_path = excluded.rel_path,
                title = excluded.title,
                kind = excluded.kind,
                source_type = excluded.source_type,
                company = excluded.company,
                role = excluded.role,
                status = excluded.status,
                tags = excluded.tags,
                metadata = excluded.metadata,
                body = excluded.body,
                sha256 = excluded.sha256,
                modified_at = excluded.modified_at,
                indexed_at = excluded.indexed_at
            """,
            (
                document.path,
                document.rel_path,
                document.title,
                document.kind,
                document.source_type,
                document.company,
                document.role,
                document.status,
                json.dumps(document.tags),
                json.dumps(document.metadata),
                document.body,
                document.sha256,
                document.modified_at,
                document.indexed_at,
            ),
        )
        self._conn.commit()
        return document.path

    def ingest_documents(self, documents: list[CareerDocument]) -> int:
        """Bulk upsert documents and return the number processed."""

        if not documents:
            return 0

        active_paths = {document.path for document in documents}
        for document in documents:
            self.upsert_document(document)

        placeholders = ",".join("?" for _ in active_paths)
        self._conn.execute(
            f"DELETE FROM documents WHERE path NOT IN ({placeholders})",
            list(active_paths),
        )
        self._conn.commit()
        return len(documents)

    def get_document(self, identifier: str | Path) -> dict[str, Any] | None:
        """Fetch a document by absolute path or repo-relative path."""

        key = str(identifier)
        row = self._conn.execute(
            "SELECT * FROM documents WHERE path = ? OR rel_path = ?",
            (key, key),
        ).fetchone()
        if row is None:
            return None
        return _row_to_dict(row)

    def list_documents(
        self,
        *,
        kind: str = "",
        company: str = "",
        status: str = "",
        kinds: list[str] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List documents with optional filters."""

        clauses: list[str] = []
        params: list[Any] = []

        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if company:
            clauses.append("company = ?")
            params.append(company)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if kinds:
            placeholders = ",".join("?" for _ in kinds)
            clauses.append(f"kind IN ({placeholders})")
            params.extend(kinds)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)

        rows = self._conn.execute(
            f"""
            SELECT *
            FROM documents
            {where}
            ORDER BY
                CASE WHEN company = '' THEN 1 ELSE 0 END,
                company,
                CASE WHEN role = '' THEN 1 ELSE 0 END,
                role,
                title
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def search_documents(
        self,
        query: str,
        *,
        kind: str = "",
        company: str = "",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Search indexed documents with FTS5 and a simple fallback."""

        if not query.strip():
            return []

        clauses: list[str] = []
        params: list[Any] = [query]

        if kind:
            clauses.append("d.kind = ?")
            params.append(kind)
        if company:
            clauses.append("d.company = ?")
            params.append(company)

        where = f"AND {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)

        try:
            rows = self._conn.execute(
                f"""
                SELECT d.*
                FROM documents AS d
                JOIN documents_fts ON documents_fts.rowid = d.rowid
                WHERE documents_fts MATCH ?
                {where}
                ORDER BY bm25(documents_fts)
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [_row_to_dict(row) for row in rows]
        except sqlite3.OperationalError:
            return self._like_search(query, kind=kind, company=company, limit=limit)

    def _like_search(
        self,
        query: str,
        *,
        kind: str = "",
        company: str = "",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        keywords = [part.strip().lower() for part in query.split() if part.strip()]
        if not keywords:
            return []

        clauses: list[str] = []
        params: list[Any] = []

        for keyword in keywords:
            clauses.append(
                "(lower(title) LIKE ? OR lower(body) LIKE ? OR lower(tags) LIKE ?)"
            )
            pattern = f"%{keyword}%"
            params.extend([pattern, pattern, pattern])

        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if company:
            clauses.append("company = ?")
            params.append(company)

        params.append(limit)
        rows = self._conn.execute(
            f"""
            SELECT *
            FROM documents
            WHERE {" AND ".join(clauses)}
            ORDER BY title
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def stats(self) -> dict[str, int]:
        """Return headline store statistics."""

        docs_count = _scalar_int(self._conn, "SELECT COUNT(*) FROM documents")
        company_count = _scalar_int(
            self._conn,
            "SELECT COUNT(DISTINCT company) FROM documents WHERE company <> ''",
        )
        kind_count = _scalar_int(
            self._conn, "SELECT COUNT(DISTINCT kind) FROM documents"
        )
        return {
            "documents": docs_count,
            "companies": company_count,
            "kinds": kind_count,
        }

    def close(self) -> None:
        self._conn.close()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["tags"] = json.loads(data.get("tags", "[]"))
    data["metadata"] = json.loads(data.get("metadata", "{}"))
    return data


def _scalar_int(conn: sqlite3.Connection, query: str) -> int:
    row = conn.execute(query).fetchone()
    if row is None:
        return 0
    value = row[0]
    return int(value) if value is not None else 0
