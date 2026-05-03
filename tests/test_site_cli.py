"""CLI tests for the site generate command."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from typer.testing import CliRunner

from careeros.career.cli import app
from careeros.career.models import CareerDocument
from careeros.career.site.models import SiteDeployment
from careeros.career.site.registry import SiteRegistry
from careeros.career.store import CareerStore

runner = CliRunner()


def _make_doc(
    tmp_path: Path,
    *,
    name: str,
    kind: str,
    tags: list[str] | None = None,
    body: str = "",
    company: str = "",
    role: str = "",
    metadata: dict[str, object] | None = None,
) -> CareerDocument:
    """Helper to build a CareerDocument rooted under tmp_path."""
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
        sha256="abc123",
        modified_at="2026-01-01T00:00:00+00:00",
        metadata=metadata or {},
    )


def _seed_store(tmp_path: Path) -> tuple[Path, Path]:
    """Seed a CareerStore with a posting and supporting docs.

    Returns (posting_path, db_path).
    """
    db_path = tmp_path / "career.db"
    store = CareerStore(path=db_path)

    posting_dir = tmp_path / "db" / "jobs" / "Acme" / "Engineer"
    posting_dir.mkdir(parents=True, exist_ok=True)
    posting_file = posting_dir / "post.md"
    posting_file.write_text(
        "---\n"
        "title: Acme Engineer\n"
        "kind: job_posting\n"
        "company: Acme\n"
        "role: Engineer\n"
        "tags:\n  - python\n  - forecasting\n"
        "---\n"
        "# Posting\n\n"
        "Need python and forecasting skills.\n",
        encoding="utf-8",
    )

    posting = _make_doc(
        tmp_path,
        name="jobs/Acme/Engineer/post",
        kind="job_posting",
        tags=["python", "forecasting"],
        body="Need python and forecasting skills.",
        company="Acme",
        role="Engineer",
    )
    # Override path to match the real file
    posting = CareerDocument(
        path=str(posting_file),
        rel_path=str(posting_file.relative_to(tmp_path)),
        title="Acme Engineer",
        kind="job_posting",
        source_type="markdown",
        company="Acme",
        role="Engineer",
        tags=["python", "forecasting"],
        body="Need python and forecasting skills.",
        sha256="abc123",
        modified_at="2026-01-01T00:00:00+00:00",
        metadata={},
    )
    experience = _make_doc(
        tmp_path,
        name="prev-experience",
        kind="experience",
        tags=["python", "forecasting"],
        body="- Built forecasting pipeline\n- Deployed to production",
        company="PrevCo",
        role="Engineer",
        metadata={"start": "2021-01", "end": "2023-12"},
    )
    skill = _make_doc(
        tmp_path,
        name="python-skill",
        kind="skill",
        tags=["python"],
        body="Expert python developer with 10 years experience.",
    )

    store.upsert_document(posting)
    store.upsert_document(experience)
    store.upsert_document(skill)
    store.close()

    return posting_file, db_path


def test_generate_help() -> None:
    """The generate --help flag shows usage and expected options."""
    result = runner.invoke(app, ["site", "generate", "--help"])
    assert result.exit_code == 0
    assert "posting-path" in result.output.lower() or "POSTING_PATH" in result.output
    assert "--resume" in result.output
    assert "--output" in result.output
    assert "--db" in result.output
    assert "--root" in result.output


def test_generate_creates_site(tmp_path: Path) -> None:
    """Generate command produces an index.html under the default site dir."""
    posting_file, db_path = _seed_store(tmp_path)

    result = runner.invoke(
        app,
        [
            "site",
            "generate",
            str(posting_file),
            "--db",
            str(db_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Site generated" in result.output

    site_dir = posting_file.parent / "site"
    assert (site_dir / "index.html").exists()


def test_generate_custom_output(tmp_path: Path) -> None:
    """Generate command writes to a custom --output directory."""
    posting_file, db_path = _seed_store(tmp_path)
    custom_out = tmp_path / "custom_site"

    result = runner.invoke(
        app,
        [
            "site",
            "generate",
            str(posting_file),
            "--db",
            str(db_path),
            "--output",
            str(custom_out),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (custom_out / "index.html").exists()


def test_generate_missing_posting(tmp_path: Path) -> None:
    """Generate with a nonexistent posting file exits with code 1."""
    result = runner.invoke(
        app,
        [
            "site",
            "generate",
            str(tmp_path / "missing.md"),
        ],
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_generate_with_resume(tmp_path: Path) -> None:
    """The --resume flag passes through and is reported in output."""
    posting_file, db_path = _seed_store(tmp_path)

    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"%PDF-1.4 fake")

    result = runner.invoke(
        app,
        [
            "site",
            "generate",
            str(posting_file),
            "--db",
            str(db_path),
            "--resume",
            str(resume),
        ],
    )
    assert result.exit_code == 0, result.output

    site_dir = posting_file.parent / "site"
    assert (site_dir / "index.html").exists()
    # Resume PDF should be copied into the site dir
    assert (site_dir / "resume.pdf").exists()


def test_preview_help() -> None:
    """The preview --help flag shows usage."""
    result = runner.invoke(app, ["site", "preview", "--help"])
    assert result.exit_code == 0
    assert "posting-path" in result.output.lower() or "POSTING_PATH" in result.output


# ------------------------------------------------------------------
# deploy / list / revoke tests
# ------------------------------------------------------------------


def _make_deployment(
    *,
    token: str = "test-token-abc",
    company: str = "Acme",
    role: str = "Engineer",
    status: str = "active",
    expires_days: int = 7,
    local_path: Path = Path("/tmp/site"),
) -> SiteDeployment:
    """Build a SiteDeployment for testing."""
    now = datetime.now(timezone.utc)
    return SiteDeployment(
        token=token,
        company=company,
        role=role,
        url=f"file:///tmp/.serve/j/{token}/index.html",
        created_at=now,
        expires_at=now + timedelta(days=expires_days),
        status=status,
        local_path=local_path,
    )


def test_deploy_help() -> None:
    """The deploy --help flag shows usage and expected options."""
    result = runner.invoke(app, ["site", "deploy", "--help"])
    assert result.exit_code == 0
    assert (
        "posting-path" in result.output.lower()
        or "POSTING_PATH" in result.output
    )
    assert "--resume" in result.output
    assert "--expires" in result.output
    assert "--bucket" in result.output
    assert "--db" in result.output


def test_deploy_creates_site_and_registers(tmp_path: Path) -> None:
    """Deploy generates a site, deploys locally, and registers it."""
    posting_file, db_path = _seed_store(tmp_path)

    result = runner.invoke(
        app,
        [
            "site",
            "deploy",
            str(posting_file),
            "--db",
            str(db_path),
        ],
        env={"CAREEROS_SITE_BUCKET": ""},
    )
    assert result.exit_code == 0, result.output
    assert "Site deployed" in result.output
    assert "Acme" in result.output
    assert "Engineer" in result.output

    # Verify site files were generated
    site_dir = posting_file.parent / "site"
    assert (site_dir / "index.html").exists()

    # Verify registration in registry
    registry = SiteRegistry(db_path)
    active = registry.list_active()
    registry.close()
    assert len(active) >= 1
    dep = active[0]
    assert dep.company == "Acme"
    assert dep.role == "Engineer"
    assert dep.status == "active"


def test_list_shows_deployments(tmp_path: Path) -> None:
    """List command shows deployed sites in a table."""
    reg_path = tmp_path / "sites.db"
    registry = SiteRegistry(reg_path)
    dep = _make_deployment(company="WidgetCo", role="SRE")
    registry.register(dep)
    registry.close()

    result = runner.invoke(
        app,
        ["site", "list", "--db", str(reg_path)],
    )
    assert result.exit_code == 0, result.output
    assert "WidgetCo" in result.output
    assert "SRE" in result.output


def test_list_empty(tmp_path: Path) -> None:
    """List on an empty registry prints a clean message."""
    reg_path = tmp_path / "sites.db"
    # Create the registry so the DB schema exists
    registry = SiteRegistry(reg_path)
    registry.close()

    result = runner.invoke(
        app,
        ["site", "list", "--db", str(reg_path)],
    )
    assert result.exit_code == 0, result.output
    assert "No deployments found" in result.output


def test_list_all_includes_revoked(tmp_path: Path) -> None:
    """List --all includes revoked deployments."""
    reg_path = tmp_path / "sites.db"
    registry = SiteRegistry(reg_path)
    active_dep = _make_deployment(
        token="active-tok", company="ActiveCo", role="Dev"
    )
    revoked_dep = _make_deployment(
        token="revoked-tok",
        company="RevokedCo",
        role="Ops",
        status="revoked",
    )
    registry.register(active_dep)
    registry.register(revoked_dep)
    registry.close()

    result = runner.invoke(
        app,
        ["site", "list", "--all", "--db", str(reg_path)],
    )
    assert result.exit_code == 0, result.output
    assert "ActiveCo" in result.output
    assert "RevokedCo" in result.output


def test_revoke_command(tmp_path: Path) -> None:
    """Revoke marks a deployment as revoked in the registry."""
    reg_path = tmp_path / "sites.db"
    registry = SiteRegistry(reg_path)
    dep = _make_deployment(token="revoke-me", company="RevokeCo", role="QA")
    registry.register(dep)
    registry.close()

    result = runner.invoke(
        app,
        ["site", "revoke", "revoke-me", "--yes", "--db", str(reg_path)],
    )
    assert result.exit_code == 0, result.output
    assert "revoked" in result.output.lower()

    # Verify status in registry
    registry = SiteRegistry(reg_path)
    updated = registry.get("revoke-me")
    registry.close()
    assert updated is not None
    assert updated.status == "revoked"


def test_revoke_not_found(tmp_path: Path) -> None:
    """Revoke with a nonexistent token exits with error."""
    reg_path = tmp_path / "sites.db"
    registry = SiteRegistry(reg_path)
    registry.close()

    result = runner.invoke(
        app,
        [
            "site",
            "revoke",
            "nonexistent-token",
            "--yes",
            "--db",
            str(reg_path),
        ],
    )
    assert result.exit_code == 1
    assert "not found" in result.output.lower()
