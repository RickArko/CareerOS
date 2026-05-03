"""CLI commands for per-job portfolio site generation."""

from __future__ import annotations

import os
import re
import secrets
import shutil
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from careeros.config import load as load_careeros_config

from ..store import CareerStore
from .deployer import (
    deploy_local,
    deploy_public_prefix,
    deploy_to_s3,
    remove_from_s3,
    remove_public_prefix,
    verify_public_upload,
)
from .generator import select_site_content
from .models import SiteDeployment
from .registry import SiteRegistry, _row_to_deployment
from .renderer import render_job_site


def _default_publish_domain() -> str:
    return load_careeros_config().site.domain or "example.com"


def _default_site_bucket() -> str:
    return load_careeros_config().site.bucket


def _slug(value: str) -> str:
    """Lowercase, collapse non-alnum to hyphens, trim."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


site_app = typer.Typer(
    name="site",
    help="Per-job portfolio site generator.",
    no_args_is_help=True,
)
console = Console()


@site_app.command("generate")
def site_generate(
    posting_path: Annotated[
        Path,
        typer.Argument(help="Path to job posting markdown."),
    ],
    resume: Annotated[
        Path | None,
        typer.Option("--resume", help="Path to resume PDF."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Output directory."),
    ] = None,
    root: Annotated[
        Path,
        typer.Option("--root", help="CareerOS db root."),
    ] = Path("db"),
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
) -> Path:
    """Generate a tailored portfolio site for a job posting."""

    resolved = posting_path.expanduser().resolve()
    if not resolved.exists():
        console.print(f"[red]Posting file not found:[/] {posting_path}")
        raise typer.Exit(1)

    store = CareerStore(db)
    try:
        data = select_site_content(store, resolved, resume_path=resume)
    except FileNotFoundError:
        store.close()
        console.print(f"[red]Posting not found in catalog:[/] {posting_path}")
        console.print(
            "[dim]Run `careeros career ingest` after adding or changing files.[/]"
        )
        raise typer.Exit(1) from None

    output_dir = output if output is not None else resolved.parent / "site"
    index_path = render_job_site(data, output_dir, resume_pdf=resume)
    store.close()

    console.print(f"[green]Site generated:[/] {index_path}")
    console.print(
        f"  [dim]Company:[/] {data.company or 'n/a'}\n"
        f"  [dim]Role:[/]    {data.role or 'n/a'}\n"
        f"  [dim]Sections:[/] "
        f"{len(data.experiences)} experiences, "
        f"{len(data.projects)} projects, "
        f"{len(data.skills)} skills\n"
        f"  [dim]Output:[/]  {output_dir}"
    )

    return index_path


@site_app.command("preview")
def site_preview(
    posting_path: Annotated[
        Path,
        typer.Argument(help="Path to job posting markdown."),
    ],
    resume: Annotated[
        Path | None,
        typer.Option("--resume", help="Path to resume PDF."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Output directory."),
    ] = None,
    root: Annotated[
        Path,
        typer.Option("--root", help="CareerOS db root."),
    ] = Path("db"),
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
) -> None:
    """Generate a tailored portfolio site and open it in the browser."""

    index_path = site_generate(
        posting_path=posting_path,
        resume=resume,
        output=output,
        root=root,
        db=db,
    )
    url = index_path.as_uri()
    console.print(f"[dim]Opening:[/] {url}")
    webbrowser.open(url)


# ------------------------------------------------------------------
# Default registry path
# ------------------------------------------------------------------

_DEFAULT_REGISTRY_DB = Path.home() / ".careeros" / "career" / "sites.db"


def _registry_path(db: Path | None) -> Path:
    """Resolve the registry database path."""
    if db is not None:
        return db
    return Path(os.environ.get("CAREEROS_SITE_DB", str(_DEFAULT_REGISTRY_DB)))


def _list_all_deployments(
    registry: SiteRegistry,
) -> list[SiteDeployment]:
    """Return all deployments regardless of status."""
    rows = registry._conn.execute(
        "SELECT * FROM site_deployments ORDER BY created_at DESC",
    ).fetchall()
    return [_row_to_deployment(r) for r in rows]


# ------------------------------------------------------------------
# deploy
# ------------------------------------------------------------------


@site_app.command("deploy")
def site_deploy(
    posting_path: Annotated[
        Path,
        typer.Argument(help="Path to job posting markdown."),
    ],
    resume: Annotated[
        Path | None,
        typer.Option("--resume", help="Path to resume PDF."),
    ] = None,
    expires: Annotated[
        int,
        typer.Option("--expires", help="Days until link expires."),
    ] = 7,
    bucket: Annotated[
        str | None,
        typer.Option("--bucket", help="S3 bucket name."),
    ] = None,
    no_generate: Annotated[
        bool,
        typer.Option(
            "--no-generate",
            help="Deploy existing site/ directory without re-generating.",
        ),
    ] = False,
    root: Annotated[
        Path,
        typer.Option("--root", help="CareerOS db root."),
    ] = Path("db"),
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
) -> None:
    """Generate and deploy a tailored portfolio site for a job posting.

    Use --no-generate to deploy an existing site/ directory as-is,
    preserving any manual edits to the HTML.
    """

    resolved = posting_path.expanduser().resolve()
    if not resolved.exists():
        console.print(f"[red]Posting file not found:[/] {posting_path}")
        raise typer.Exit(1)

    output_dir = resolved.parent / "site"
    company = "unknown"
    role = "unknown"

    if no_generate:
        # Deploy existing site directory without re-generating.
        if not (output_dir / "index.html").exists():
            console.print(
                f"[red]No site found at:[/] {output_dir}\n"
                "[dim]Run `site generate` first, or remove --no-generate.[/]"
            )
            raise typer.Exit(1)
        # Infer company/role from posting frontmatter.
        store = CareerStore(db)
        doc = store.get_document(str(resolved))
        store.close()
        if doc is not None:
            company = str(doc.get("company", "")) or company
            role = str(doc.get("role", "")) or role
    else:
        # Generate site from scratch via the briefing engine.
        store = CareerStore(db)
        try:
            data = select_site_content(store, resolved, resume_path=resume)
        except FileNotFoundError:
            store.close()
            console.print(f"[red]Posting not found in catalog:[/] {posting_path}")
            console.print(
                "[dim]Run `careeros career ingest` after adding or changing files.[/]"
            )
            raise typer.Exit(1) from None

        render_job_site(data, output_dir, resume_pdf=resume)
        store.close()
        company = data.company or company
        role = data.role or role

    # --- resolve bucket ---
    effective_bucket = (
        bucket or _default_site_bucket() or os.environ.get("CAREEROS_SITE_BUCKET")
    )

    # --- generate token ---
    token = secrets.token_urlsafe(16)

    # --- deploy ---
    if effective_bucket:
        try:
            url = deploy_to_s3(output_dir, token, effective_bucket, expires)
        except ImportError:
            console.print(
                "[yellow]boto3 not installed; falling back to local deployment.[/]"
            )
            serve_dir = output_dir.parent / ".serve"
            url = deploy_local(output_dir, token, serve_dir)
    else:
        serve_dir = output_dir.parent / ".serve"
        url = deploy_local(output_dir, token, serve_dir)

    # --- register ---
    now = datetime.now(timezone.utc)
    deployment = SiteDeployment(
        token=token,
        company=company,
        role=role,
        url=url,
        created_at=now,
        expires_at=now + timedelta(days=expires),
        status="active",
        local_path=output_dir,
    )
    reg_path = _registry_path(db)
    registry = SiteRegistry(reg_path)
    registry.register(deployment)
    registry.prune_expired()
    registry.close()

    # --- print summary ---
    console.print("\n[green bold]Site deployed![/]")
    console.print(
        f"  [dim]Company:[/]  {company}\n"
        f"  [dim]Role:[/]     {role}\n"
        f"  [dim]URL:[/]      {url}\n"
        f"  [dim]Expires:[/]  {deployment.expires_at:%Y-%m-%d %H:%M UTC}\n"
        f"  [dim]Token:[/]    {token}"
    )


# ------------------------------------------------------------------
# publish — durable public subdomain (e.g. <company>.<your-domain>)
# ------------------------------------------------------------------


@site_app.command("publish")
def site_publish(
    posting_path: Annotated[
        Path,
        typer.Argument(help="Path to job posting markdown."),
    ],
    prefix: Annotated[
        str | None,
        typer.Option(
            "--prefix",
            help="Subdomain/S3 prefix. Defaults to slugified company name.",
        ),
    ] = None,
    bucket: Annotated[
        str | None,
        typer.Option("--bucket", help="S3 bucket name."),
    ] = None,
    domain: Annotated[
        str | None,
        typer.Option(
            "--domain",
            help="Public apex domain. Defaults to site.domain in careeros.toml.",
        ),
    ] = None,
    skip_regen: Annotated[
        bool,
        typer.Option(
            "--skip-regen",
            help="Skip site regeneration and publish existing site/ as-is.",
        ),
    ] = False,
    resume: Annotated[
        Path | None,
        typer.Option(
            "--resume",
            help="Path to resume PDF. Defaults to posting folder's resume.pdf.",
        ),
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
) -> None:
    """Publish a site to its durable public subdomain path (e.g. <company>.<your-domain>).

    Unlike ``deploy`` (which writes to a pre-signed ``j/{token}/`` path that expires),
    this uploads to a fixed ``s3://{bucket}/{prefix}/`` path fronted by a public
    CloudFront alias. Always regenerates from current sources unless
    ``--skip-regen`` is passed, syncs ``site/resume.pdf`` from the posting folder's
    ``resume.pdf``, uploads, and verifies each object's ETag against its local md5.
    """

    if domain is None:
        domain = _default_publish_domain()

    resolved = posting_path.expanduser().resolve()
    if not resolved.exists():
        console.print(f"[red]Posting file not found:[/] {posting_path}")
        raise typer.Exit(1)

    folder = resolved.parent
    site_dir = folder / "site"

    # Resolve company + role for the prefix and summary.
    store = CareerStore(db)
    doc = store.get_document(str(resolved))
    company = str(doc.get("company", "")) if doc else ""
    role = str(doc.get("role", "")) if doc else ""

    if not prefix:
        if not company:
            store.close()
            console.print(
                "[red]--prefix required[/] (posting has no company and no prefix was passed)"
            )
            raise typer.Exit(1)
        prefix = _slug(company)

    top_resume = (resume or (folder / "resume.pdf")).expanduser().resolve()

    if not skip_regen:
        try:
            data = select_site_content(
                store,
                resolved,
                resume_path=top_resume if top_resume.exists() else None,
            )
        except FileNotFoundError:
            store.close()
            console.print(f"[red]Posting not found in catalog:[/] {posting_path}")
            console.print("[dim]Run `careeros career ingest` first.[/]")
            raise typer.Exit(1) from None
        render_job_site(
            data,
            site_dir,
            resume_pdf=top_resume if top_resume.exists() else None,
        )
        company = data.company or company
        role = data.role or role

    store.close()

    if not (site_dir / "index.html").exists():
        console.print(
            f"[red]No index.html at[/] {site_dir}.\n"
            "[dim]Remove --skip-regen, or run `careeros career site generate` first.[/]"
        )
        raise typer.Exit(1)

    # Sync site/resume.pdf from the posting folder's resume.pdf when the top-level
    # is newer — prevents the stale-PDF bug where `site generate` captured an old
    # copy before a later `career export` rewrote the top-level one.
    site_resume = site_dir / "resume.pdf"
    if top_resume.exists():
        top_mtime = top_resume.stat().st_mtime
        site_mtime = site_resume.stat().st_mtime if site_resume.exists() else 0.0
        if top_mtime > site_mtime + 1:  # 1s tolerance for filesystem jitter
            shutil.copy2(top_resume, site_resume)
            console.print(
                f"[dim]synced resume.pdf →[/] {site_resume} "
                f"[dim](top-level was newer)[/]"
            )

    effective_bucket = (
        bucket or _default_site_bucket() or os.environ.get("CAREEROS_SITE_BUCKET")
    )
    if not effective_bucket:
        console.print(
            "[red]No bucket specified.[/] Pass --bucket or set CAREEROS_SITE_BUCKET."
        )
        raise typer.Exit(1)

    # Upload.
    try:
        uploaded = deploy_public_prefix(site_dir, effective_bucket, prefix)
    except ImportError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from None

    # Verify.
    verifications = verify_public_upload(site_dir, effective_bucket, prefix)

    public_url = f"https://{prefix}.{domain}"

    console.print("\n[green bold]Published![/]")
    console.print(
        f"  [dim]Company:[/]  {company or '(unknown)'}\n"
        f"  [dim]Role:[/]     {role or '(unknown)'}\n"
        f"  [dim]Prefix:[/]   {prefix}\n"
        f"  [dim]Bucket:[/]   {effective_bucket}\n"
        f"  [dim]URL:[/]      {public_url}"
    )
    console.print("\n  [dim]Uploaded:[/]")
    for name, uri in uploaded.items():
        match = verifications.get(name)
        marker = (
            "[green]✓[/]" if match else "[red]✗[/]" if match is False else "[dim]?[/]"
        )
        console.print(f"    {marker} {name} → {uri}")

    if any(v is False for v in verifications.values()):
        console.print(
            "\n[yellow]Warning:[/] one or more uploaded objects do not match local. "
            "S3 may have received corrupted bytes; re-run publish."
        )

    console.print(
        "\n[dim]CloudFront edge TTL is ~5 min. Hard-refresh or open the URL with "
        "?cb=<n> in a new tab. Browsers also cache PDFs beyond HTTP — "
        "open the resume in incognito if the old one persists.[/]"
    )


# ------------------------------------------------------------------
# unpublish — drop objects under a public prefix
# ------------------------------------------------------------------


@site_app.command("unpublish")
def site_unpublish(
    prefix: Annotated[
        str,
        typer.Argument(help="S3 prefix to remove (e.g. 'exactera')."),
    ],
    bucket: Annotated[
        str | None,
        typer.Option("--bucket", help="S3 bucket name."),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Skip confirmation."),
    ] = False,
) -> None:
    """Delete every object under ``s3://{bucket}/{prefix}/``."""

    effective_bucket = (
        bucket or _default_site_bucket() or os.environ.get("CAREEROS_SITE_BUCKET")
    )
    if not effective_bucket:
        console.print(
            "[red]No bucket specified.[/] Pass --bucket or set CAREEROS_SITE_BUCKET."
        )
        raise typer.Exit(1)

    if not yes:
        typer.confirm(
            f"Delete everything under s3://{effective_bucket}/{prefix}/ ?",
            abort=True,
        )

    count = remove_public_prefix(effective_bucket, prefix)
    console.print(f"[green]Removed[/] {count} object(s) under {prefix}/")


# ------------------------------------------------------------------
# list
# ------------------------------------------------------------------


@site_app.command("list")
def list_sites(
    all_: Annotated[
        bool,
        typer.Option("--all", help="Include expired/revoked deployments."),
    ] = False,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
) -> None:
    """List deployed portfolio sites."""

    reg_path = _registry_path(db)
    registry = SiteRegistry(reg_path)
    registry.prune_expired()

    deployments = _list_all_deployments(registry) if all_ else registry.list_active()
    registry.close()

    if not deployments:
        console.print("[dim]No deployments found.[/]")
        return

    now = datetime.now(timezone.utc)
    table = Table(title="Site Deployments")
    table.add_column("Company", style="bold")
    table.add_column("Role")
    table.add_column("URL")
    table.add_column("Expires")
    table.add_column("Status")

    for dep in deployments:
        remaining = dep.expires_at - now
        if dep.status == "active" and remaining.total_seconds() > 0:
            style = "yellow" if remaining.days < 2 else "green"
        else:
            style = "dim"

        table.add_row(
            dep.company,
            dep.role,
            dep.url,
            f"{dep.expires_at:%Y-%m-%d}",
            f"[{style}]{dep.status}[/{style}]",
        )

    console.print(table)


# ------------------------------------------------------------------
# revoke
# ------------------------------------------------------------------


@site_app.command("revoke")
def site_revoke(
    token: Annotated[
        str,
        typer.Argument(help="Deployment token to revoke."),
    ],
    bucket: Annotated[
        str | None,
        typer.Option("--bucket", help="S3 bucket name."),
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite database path."),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Skip confirmation."),
    ] = False,
) -> None:
    """Revoke a deployed portfolio site by its token."""

    reg_path = _registry_path(db)
    registry = SiteRegistry(reg_path)
    deployment = registry.get(token)

    if deployment is None:
        registry.close()
        console.print(f"[red]Deployment not found:[/] {token}")
        raise typer.Exit(1)

    if not yes:
        console.print(
            f"  [dim]Company:[/] {deployment.company}\n"
            f"  [dim]Role:[/]    {deployment.role}\n"
            f"  [dim]URL:[/]     {deployment.url}"
        )
        typer.confirm("Revoke this deployment?", abort=True)

    registry.revoke(token)
    registry.close()

    effective_bucket = (
        bucket or _default_site_bucket() or os.environ.get("CAREEROS_SITE_BUCKET")
    )
    if effective_bucket:
        remove_from_s3(token, effective_bucket)

    console.print(f"[green]Deployment revoked:[/] {token}")
