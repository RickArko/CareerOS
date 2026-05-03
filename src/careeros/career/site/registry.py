"""SQLite-backed registry for site deployments."""

from __future__ import annotations

import contextlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import SiteDeployment

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_deployments (
    token       TEXT PRIMARY KEY,
    company     TEXT NOT NULL,
    role        TEXT NOT NULL,
    url         TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'active',
    local_path  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_deployments_status
    ON site_deployments(status);
CREATE INDEX IF NOT EXISTS idx_deployments_company
    ON site_deployments(company);
"""


class SiteRegistry:
    """Track deployed job-application sites."""

    def __init__(self, db_path: Path) -> None:
        db_path = db_path.expanduser()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(PermissionError):
            db_path.parent.chmod(0o700)

        self._path = db_path
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._ensure_schema()

        with contextlib.suppress(PermissionError):
            db_path.chmod(0o600)

    # ------------------------------------------------------------------
    # Schema
    # ------------------------------------------------------------------

    def _ensure_schema(self) -> None:
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def register(self, deployment: SiteDeployment) -> None:
        """Insert a new deployment record."""
        self._conn.execute(
            """
            INSERT INTO site_deployments
                (token, company, role, url, created_at, expires_at,
                 status, local_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                deployment.token,
                deployment.company,
                deployment.role,
                deployment.url,
                deployment.created_at.isoformat(),
                deployment.expires_at.isoformat(),
                deployment.status,
                str(deployment.local_path),
            ),
        )
        self._conn.commit()

    def get(self, token: str) -> SiteDeployment | None:
        """Fetch a single deployment by token."""
        row = self._conn.execute(
            "SELECT * FROM site_deployments WHERE token = ?",
            (token,),
        ).fetchone()
        if row is None:
            return None
        return _row_to_deployment(row)

    def list_active(self) -> list[SiteDeployment]:
        """Return active, non-expired deployments (auto-prunes first)."""
        self.prune_expired()
        rows = self._conn.execute(
            "SELECT * FROM site_deployments WHERE status = 'active'"
            " ORDER BY created_at DESC",
        ).fetchall()
        return [_row_to_deployment(r) for r in rows]

    def revoke(self, token: str) -> None:
        """Mark a deployment as revoked."""
        self._conn.execute(
            "UPDATE site_deployments SET status = 'revoked' WHERE token = ?",
            (token,),
        )
        self._conn.commit()

    def prune_expired(self) -> int:
        """Flip active deployments past their expiry to 'expired'.

        Returns the number of rows updated.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        cursor = self._conn.execute(
            "UPDATE site_deployments SET status = 'expired'"
            " WHERE status = 'active' AND expires_at < ?",
            (now_iso,),
        )
        self._conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        """Close the underlying database connection."""
        self._conn.close()


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _row_to_deployment(row: sqlite3.Row) -> SiteDeployment:
    return SiteDeployment(
        token=row["token"],
        company=row["company"],
        role=row["role"],
        url=row["url"],
        created_at=datetime.fromisoformat(row["created_at"]),
        expires_at=datetime.fromisoformat(row["expires_at"]),
        status=row["status"],
        local_path=Path(row["local_path"]),
    )
