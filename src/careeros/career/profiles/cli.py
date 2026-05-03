"""CLI commands for profile variant generation."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from careeros.config import load as load_careeros_config
from careeros.config import owner_dir

from ..parser import scan_documents
from ..store import CareerStore
from .generator import generate_profiles, generate_profiles_json
from .lenses import LENSES
from .renderer import render_comparison_html


def _default_comparison_output() -> Path:
    """Default profile-comparison.html path under the configured owner dir."""

    config = load_careeros_config()
    return owner_dir(config.workspace.db_root, config.owner) / "profile-comparison.html"


app = typer.Typer(
    name="profiles",
    help="Generate and compare profile variants from the career database.",
    no_args_is_help=True,
)
console = Console()

ROOT_OPT = Annotated[
    Path,
    typer.Option("--root", help="Root db directory."),
]
DB_OPT = Annotated[
    Path | None,
    typer.Option("--db", help="Path to the SQLite career catalog."),
]


@app.command("generate")
def profiles_generate(
    root: ROOT_OPT = Path("db"),
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output HTML file path. Defaults to db/<owner>/profile-comparison.html.",
        ),
    ] = None,
    db: DB_OPT = None,
) -> None:
    """Generate the profile comparison HTML from the career database."""

    target = output if output is not None else _default_comparison_output()
    documents = scan_documents(root)
    store = CareerStore(db)
    store.ingest_documents(documents)

    profiles = generate_profiles(store)
    store.close()

    html = render_comparison_html(profiles)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")

    console.print(f"[green]Generated:[/] {output}")
    console.print(
        f"[dim]{len(profiles)} profile variants from {len(documents)} career docs[/]"
    )


@app.command("json")
def profiles_json(
    root: ROOT_OPT = Path("db"),
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Output JSON file (omit for stdout)."),
    ] = None,
    db: DB_OPT = None,
) -> None:
    """Export profile variant data as JSON."""

    documents = scan_documents(root)
    store = CareerStore(db)
    store.ingest_documents(documents)

    data = generate_profiles_json(store)
    store.close()

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(data, encoding="utf-8")
        console.print(f"[green]Written:[/] {output}")
    else:
        console.print(data)


@app.command("list")
def profiles_list() -> None:
    """List available profile lenses."""

    table = Table(title="Profile Lenses", show_lines=False)
    table.add_column("ID", style="bold", width=12)
    table.add_column("Name", width=24)
    table.add_column("Best For")
    table.add_column("Color", width=10)

    for lens in LENSES:
        table.add_row(lens.id, lens.name, lens.best_for, lens.color)

    console.print(table)
