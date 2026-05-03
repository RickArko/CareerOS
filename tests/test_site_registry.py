"""Tests for the site deployment registry."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from careeros.career.site.models import SiteDeployment
from careeros.career.site.registry import SiteRegistry


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def make_deployment(
    *,
    expires_days: int = 7,
    status: str = "active",
    **kwargs: object,
) -> SiteDeployment:
    now = _now_utc()
    defaults: dict[str, object] = dict(
        token=secrets.token_urlsafe(16),
        company="TestCorp",
        role="Engineer",
        url="https://example.com/j/token",
        created_at=now,
        expires_at=now + timedelta(days=expires_days),
        status=status,
        local_path=Path("/tmp/test-site"),
    )
    defaults.update(kwargs)
    return SiteDeployment(**defaults)  # type: ignore[arg-type]


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------


def test_schema_created_on_init(tmp_path: Path) -> None:
    """SiteRegistry creates the schema table on first connect."""
    db = tmp_path / "registry.db"
    registry = SiteRegistry(db)

    import sqlite3

    conn = sqlite3.connect(str(db))
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    ]
    conn.close()
    registry.close()

    assert "site_deployments" in tables


def test_register_and_get(tmp_path: Path) -> None:
    """Registered deployment can be retrieved by token."""
    registry = SiteRegistry(tmp_path / "registry.db")
    dep = make_deployment(company="Acme", role="SRE")

    registry.register(dep)
    fetched = registry.get(dep.token)
    registry.close()

    assert fetched is not None
    assert fetched.token == dep.token
    assert fetched.company == "Acme"
    assert fetched.role == "SRE"
    assert fetched.status == "active"
    assert fetched.local_path == dep.local_path


def test_get_missing_returns_none(tmp_path: Path) -> None:
    """get() returns None for a token that does not exist."""
    registry = SiteRegistry(tmp_path / "registry.db")
    assert registry.get("nonexistent") is None
    registry.close()


def test_list_active_filters(tmp_path: Path) -> None:
    """list_active returns only active, non-expired deployments."""
    registry = SiteRegistry(tmp_path / "registry.db")

    active = make_deployment(expires_days=7)
    expired = make_deployment(expires_days=-1)
    revoked = make_deployment(status="revoked", expires_days=7)

    registry.register(active)
    registry.register(expired)
    registry.register(revoked)

    result = registry.list_active()
    registry.close()

    tokens = [d.token for d in result]
    assert active.token in tokens
    assert expired.token not in tokens
    assert revoked.token not in tokens


def test_revoke(tmp_path: Path) -> None:
    """Revoking a deployment changes its status to revoked."""
    registry = SiteRegistry(tmp_path / "registry.db")
    dep = make_deployment()

    registry.register(dep)
    registry.revoke(dep.token)
    fetched = registry.get(dep.token)
    registry.close()

    assert fetched is not None
    assert fetched.status == "revoked"


def test_prune_expired(tmp_path: Path) -> None:
    """prune_expired flips past-due active entries to expired."""
    registry = SiteRegistry(tmp_path / "registry.db")
    dep = make_deployment(expires_days=-1)

    registry.register(dep)
    pruned = registry.prune_expired()
    fetched = registry.get(dep.token)
    registry.close()

    assert pruned == 1
    assert fetched is not None
    assert fetched.status == "expired"


def test_tokens_are_urlsafe() -> None:
    """secrets.token_urlsafe produces URL-safe strings."""
    url_safe_pattern = re.compile(r"^[A-Za-z0-9_-]+$")
    for _ in range(50):
        token = secrets.token_urlsafe(16)
        assert url_safe_pattern.match(token), f"Token not URL-safe: {token}"


def test_list_active_after_prune(tmp_path: Path) -> None:
    """list_active auto-prunes expired entries, returning empty list."""
    registry = SiteRegistry(tmp_path / "registry.db")
    dep = make_deployment(expires_days=-1)

    registry.register(dep)
    result = registry.list_active()
    registry.close()

    assert result == []


def test_prune_does_not_touch_revoked(tmp_path: Path) -> None:
    """prune_expired skips already-revoked entries."""
    registry = SiteRegistry(tmp_path / "registry.db")
    dep = make_deployment(status="revoked", expires_days=-1)

    registry.register(dep)
    pruned = registry.prune_expired()
    fetched = registry.get(dep.token)
    registry.close()

    assert pruned == 0
    assert fetched is not None
    assert fetched.status == "revoked"
