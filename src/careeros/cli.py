"""CareerOS CLI entrypoint."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.prompt import Prompt

from . import __version__
from .career.cli import app as career_app
from .career.templates import ensure_scaffold
from .config import (
    PROJECT_CONFIG_FILENAME,
    GitHubConfig,
    OwnerConfig,
    SiteConfig,
    WorkspaceConfig,
    load,
    reset_cache,
    write_project_config,
)

app = typer.Typer(
    name="careeros",
    help="Local career knowledge base and job application assistant.",
    no_args_is_help=True,
    pretty_exceptions_short=True,
)
console = Console()

app.add_typer(career_app, name="career")


@app.callback(invoke_without_command=True)
def _root(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        help="Show version and exit.",
    ),
) -> None:
    if version:
        console.print(f"careeros [bold]{__version__}[/]")
        raise typer.Exit()

    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())
        raise typer.Exit()


@app.command("init")
def init_command(
    name: Annotated[
        str | None,
        typer.Option("--name", help="Owner display name (e.g. 'Jane Doe')."),
    ] = None,
    slug: Annotated[
        str | None,
        typer.Option("--slug", help="Workspace namespace under db/ (e.g. 'jane')."),
    ] = None,
    email: Annotated[
        str | None,
        typer.Option("--email", help="Public contact email."),
    ] = None,
    github: Annotated[
        str | None,
        typer.Option("--github", help="GitHub username."),
    ] = None,
    linkedin: Annotated[
        str | None,
        typer.Option("--linkedin", help="LinkedIn vanity URL slug."),
    ] = None,
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            help="Where to write careeros.toml.",
        ),
    ] = Path(PROJECT_CONFIG_FILENAME),
    db_root: Annotated[
        Path,
        typer.Option("--db-root", help="Markdown workspace root."),
    ] = Path("db"),
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Accept defaults without prompting."),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing careeros.toml."),
    ] = False,
) -> None:
    """Bootstrap a CareerOS workspace.

    Writes a project-local ``careeros.toml`` with your identity, then runs
    ``career init`` to scaffold the recommended ``db/<owner>/...`` tree.

    Re-run this any time you want to re-prompt or change identity.  Existing
    workspace files are kept unless ``--force`` is supplied to ``career init``.
    """

    if config_path.exists() and not force:
        console.print(
            f"[yellow]{config_path} already exists.[/]  Use --force to overwrite, "
            "or edit it directly."
        )
        raise typer.Exit(1)

    if not yes:
        name = name or Prompt.ask("Your display name", default="Jane Doe")
        default_slug = _suggest_slug(name)
        slug = slug or Prompt.ask("Workspace slug", default=default_slug)
        email = email or Prompt.ask("Email (optional)", default="")
        github = github or Prompt.ask("GitHub username (optional)", default="")
        linkedin = linkedin or Prompt.ask("LinkedIn vanity slug (optional)", default="")
    else:
        name = name or "CareerOS User"
        slug = slug or _suggest_slug(name)
        email = email or ""
        github = github or ""
        linkedin = linkedin or ""

    owner = OwnerConfig(
        name=name,
        slug=_normalize_slug(slug),
        email=email,
        github=github,
        linkedin=linkedin,
    )

    workspace = WorkspaceConfig(db_root=db_root)
    written = write_project_config(
        config_path,
        owner=owner,
        workspace=workspace,
        site=SiteConfig(),
        github=GitHubConfig(username=github),
    )
    reset_cache()

    console.print(f"[green]Wrote[/] {written}")

    config = load(force_reload=True)
    created, skipped = ensure_scaffold(config.workspace.db_root, owner=config.owner)

    for path in created:
        console.print(f"  [green]+[/] {path}")
    if skipped:
        console.print(f"[dim]{len(skipped)} existing files kept[/]")

    console.print(
        "\n[bold]Next steps:[/]\n"
        f"  1. Drop your materials into [cyan]{config.owner_root}[/]\n"
        "  2. Run [green]careeros career ingest[/] to index them\n"
        "  3. Run [green]careeros career list[/] to see what got indexed\n"
        "  4. Drop a job posting into "
        "[cyan]db/jobs/<Company>/posting.md[/] and run\n"
        "     [green]careeros career prepare db/jobs/<Company>/posting.md[/]\n"
    )


def _suggest_slug(name: str) -> str:
    parts = [p for p in name.lower().split() if p]
    if not parts:
        return "me"
    if len(parts) == 1:
        return parts[0]
    return parts[0][0] + parts[-1]


def _normalize_slug(slug: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in slug.strip())
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-") or "me"
