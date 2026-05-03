"""Typer commands for the local career assistant."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from .briefing import build_brief, render_brief_markdown
from .explorer import generate_explorer
from .exporter import default_export_path, export_markdown_document
from .finder.cli import app as finder_app
from .github.cli import app as github_app
from .linkedin.cli import app as linkedin_app
from .local.cli import app as local_app
from .parser import scan_documents
from .prepare import prepare_application_assets
from .profiles.cli import app as profiles_app
from .review import (
    export_to_docx,
    find_editable_docs,
    import_from_docx,
    rebuild_application,
)
from .site.cli import site_app
from .store import CareerStore
from .templates import ensure_scaffold

app = typer.Typer(
    name="career",
    help="Manage a local career knowledge base and job application workspace.",
    no_args_is_help=True,
)
app.add_typer(finder_app)
app.add_typer(github_app)
app.add_typer(linkedin_app)
app.add_typer(local_app)
app.add_typer(profiles_app)
app.add_typer(site_app)
console = Console()

ROOT_OPT = Annotated[
    Path,
    typer.Option("--root", help="Root db directory to scan or scaffold."),
]
DB_OPT = Annotated[
    Path | None,
    typer.Option("--db", help="Path to the SQLite career catalog."),
]


def _store(db: Path | None) -> CareerStore:
    return CareerStore(db)


def _resolve_target_path(target: Path, root: Path) -> str:
    if target.exists():
        return str(target.expanduser().resolve())

    candidate = root.parent / target
    if candidate.exists():
        return str(candidate.expanduser().resolve())

    nested = root / target
    if nested.exists():
        return str(nested.expanduser().resolve())

    return str(target)


@app.command("init")
def career_init(
    root: ROOT_OPT = Path("db"),
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite scaffold files if they already exist.",
        ),
    ] = False,
) -> None:
    """Create the recommended local `db/` scaffold and templates."""

    created, skipped = ensure_scaffold(root, force=force)
    console.print(f"[green]Scaffold ready:[/] {root}")

    if created:
        for path in created:
            console.print(f"  [green]+[/] {path}")
    if skipped:
        console.print(f"[dim]{len(skipped)} existing files kept[/]")


@app.command("ingest")
def career_ingest(
    root: ROOT_OPT = Path("db"),
    db: DB_OPT = None,
) -> None:
    """Scan local documents and refresh the SQLite catalog."""

    documents = scan_documents(root)
    store = _store(db)
    count = store.ingest_documents(documents)
    stats = store.stats()
    store.close()

    console.print(f"[green]Ingested[/] {count} document(s) from {root}")
    console.print(
        f"[dim]catalog: {stats['documents']} docs | "
        f"{stats['companies']} companies | {stats['kinds']} kinds[/]"
    )


@app.command("stats")
def career_stats(db: DB_OPT = None) -> None:
    """Show catalog headline statistics."""

    store = _store(db)
    stats = store.stats()
    store.close()

    table = Table(title="Career Catalog Stats")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    for key, value in stats.items():
        table.add_row(key, str(value))
    console.print(table)


@app.command("explore")
def career_explore(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output HTML file path."),
    ] = Path("dist/explorer.html"),
    db: DB_OPT = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open/--no-open", help="Open in browser after generating."),
    ] = True,
) -> None:
    """Generate an interactive HTML explorer for the career knowledge base."""

    import webbrowser

    store = _store(db)
    out = generate_explorer(store, output)
    store.close()

    console.print(f"[green]Explorer generated:[/] {out}")
    if open_browser:
        webbrowser.open(out.as_uri())


@app.command("list")
def career_list(
    kind: Annotated[str, typer.Option("--kind", help="Filter by document kind.")] = "",
    company: Annotated[
        str, typer.Option("--company", help="Filter by company name.")
    ] = "",
    status: Annotated[str, typer.Option("--status", help="Filter by status.")] = "",
    limit: Annotated[int, typer.Option("--limit", "-n")] = 20,
    db: DB_OPT = None,
) -> None:
    """List indexed documents from the career catalog."""

    store = _store(db)
    documents = store.list_documents(
        kind=kind,
        company=company,
        status=status,
        limit=limit,
    )
    store.close()

    if not documents:
        console.print(
            "[yellow]No documents found. Run `careeros career ingest` first.[/]"
        )
        return

    table = Table(title="Career Documents", show_lines=False)
    table.add_column("Kind", style="cyan", width=16)
    table.add_column("Company", width=16)
    table.add_column("Role", width=22)
    table.add_column("Title")
    table.add_column("Status", width=12)
    table.add_column("Path", style="dim")

    for document in documents:
        table.add_row(
            str(document["kind"]),
            str(document.get("company", "")),
            str(document.get("role", "")),
            str(document["title"]),
            str(document.get("status", "")),
            str(document["rel_path"]),
        )

    console.print(table)


@app.command("search")
def career_search(
    query: Annotated[str, typer.Argument(help="Search query.")],
    kind: Annotated[str, typer.Option("--kind")] = "",
    company: Annotated[str, typer.Option("--company")] = "",
    limit: Annotated[int, typer.Option("--limit", "-n")] = 10,
    db: DB_OPT = None,
) -> None:
    """Search profile and job materials with the SQLite FTS catalog."""

    store = _store(db)
    documents = store.search_documents(query, kind=kind, company=company, limit=limit)
    store.close()

    if not documents:
        console.print("[yellow]No matches found.[/]")
        return

    table = Table(title=f"Search: {query!r}", show_lines=False)
    table.add_column("Kind", style="cyan", width=16)
    table.add_column("Company", width=16)
    table.add_column("Title")
    table.add_column("Path", style="dim")

    for document in documents:
        table.add_row(
            str(document["kind"]),
            str(document.get("company", "")),
            str(document["title"]),
            str(document["rel_path"]),
        )

    console.print(table)


@app.command("brief")
def career_brief(
    target: Annotated[
        Path,
        typer.Argument(
            help="Path to a job/application document to match against profile evidence."
        ),
    ],
    root: ROOT_OPT = Path("db"),
    limit: Annotated[int, typer.Option("--limit", "-n")] = 8,
    write: Annotated[
        Path | None,
        typer.Option("--write", help="Write the brief to a markdown file."),
    ] = None,
    db: DB_OPT = None,
) -> None:
    """Build a tailored evidence brief for one target job/application file."""

    store = _store(db)
    identifier = _resolve_target_path(target, root)

    try:
        brief = build_brief(store, identifier, limit=limit)
    except FileNotFoundError:
        # Try to find matching job postings to suggest.
        suggestions = store.search_documents(str(target), kind="job_posting", limit=5)
        console.print(f"[red]Document not found in catalog:[/] {target}")
        if suggestions:
            console.print("\n[dim]Did you mean one of these?[/]")
            for doc in suggestions:
                console.print(f"  [green]careeros career brief {doc['rel_path']}[/]")
        else:
            console.print(
                "[dim]Run `careeros career ingest` after adding or changing files.[/]"
            )
        store.close()
        raise typer.Exit(1) from None

    markdown = render_brief_markdown(brief)

    if write is not None:
        write.parent.mkdir(parents=True, exist_ok=True)
        write.write_text(markdown, encoding="utf-8")
        console.print(f"[green]Brief written:[/] {write}")

    console.print(f"[bold]{brief.target_title}[/]")
    console.print(
        f"[dim]{brief.target_kind} | {brief.company or 'n/a'} | "
        f"{brief.role or 'n/a'} | {brief.target_rel_path}[/]"
    )

    if brief.supporting_docs:
        table = Table(title="Top Supporting Evidence", show_lines=False)
        table.add_column("Kind", style="cyan", width=16)
        table.add_column("Title")
        table.add_column("Overlap")
        table.add_column("Path", style="dim")

        for match in brief.supporting_docs:
            table.add_row(
                match.kind,
                match.title,
                ", ".join(match.overlap_terms),
                match.rel_path,
            )
        console.print(table)
    else:
        console.print("[yellow]No supporting profile docs matched yet.[/]")

    if brief.uncovered_terms:
        console.print(f"[yellow]Potential gaps:[/] {', '.join(brief.uncovered_terms)}")

    store.close()


@app.command("export")
def career_export(
    source: Annotated[
        Path,
        typer.Argument(help="Markdown resume or cover letter to export."),
    ],
    pdf_out: Annotated[
        Path | None,
        typer.Option("--pdf-out", help="Write PDF output to this path."),
    ] = None,
    html_out: Annotated[
        Path | None,
        typer.Option("--html-out", help="Write HTML output to this path."),
    ] = None,
) -> None:
    """Export a markdown document to recruiter-friendly HTML and PDF."""

    resolved = source.expanduser().resolve()
    if not resolved.exists():
        console.print(f"[red]Source file not found:[/] {source}")
        raise typer.Exit(1)

    if pdf_out is None and html_out is None:
        pdf_out = default_export_path(resolved, suffix=".pdf")

    try:
        result = export_markdown_document(
            resolved,
            html_out=html_out,
            pdf_out=pdf_out,
        )
    except ValueError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from None

    if result.html_path is not None:
        console.print(f"[green]HTML written:[/] {result.html_path}")
    if result.pdf_path is not None:
        console.print(f"[green]PDF written:[/] {result.pdf_path}")


@app.command("prepare")
def career_prepare(
    target: Annotated[
        str,
        typer.Argument(
            help="Path or keyword for a job posting to turn into an application workspace."
        ),
    ],
    root: ROOT_OPT = Path("db"),
    limit: Annotated[int, typer.Option("--limit", "-n")] = 8,
    mode: Annotated[
        str,
        typer.Option("--mode", help="Write mode: skip, overwrite."),
    ] = "skip",
    no_brief: Annotated[
        bool,
        typer.Option("--no-brief", help="Skip writing brief.md."),
    ] = False,
    db: DB_OPT = None,
) -> None:
    """Create reusable application drafts from an indexed job posting."""

    if mode not in ("skip", "overwrite"):
        console.print(f"[red]Invalid mode:[/] {mode}. Use 'skip' or 'overwrite'.")
        raise typer.Exit(1)

    store = _store(db)
    identifier = _resolve_target_path(Path(target), root)

    try:
        brief = build_brief(store, identifier, limit=limit)
    except FileNotFoundError:
        suggestions = store.search_documents(str(target), kind="job_posting", limit=5)
        console.print(f"[red]Document not found in catalog:[/] {target}")
        if suggestions:
            console.print("\n[dim]Did you mean one of these?[/]")
            for doc in suggestions:
                console.print(f"  [green]careeros career prepare {doc['rel_path']}[/]")
        else:
            console.print(
                "[dim]Run `careeros career ingest` after adding or changing files.[/]"
            )
        store.close()
        raise typer.Exit(1) from None

    if brief.target_kind != "job_posting":
        console.print(
            f"[red]Prepare expects a job_posting target, got:[/] {brief.target_kind}"
        )
        store.close()
        raise typer.Exit(1)

    posting_doc = store.get_document(brief.target_path)
    store.close()
    if posting_doc is None:
        console.print(f"[red]Posting not found in catalog:[/] {brief.target_rel_path}")
        raise typer.Exit(1)

    result = prepare_application_assets(
        brief,
        posting_doc,
        mode=mode,
        write_brief=not no_brief,
    )

    for path in result.written:
        console.print(f"[green]Prepared:[/] {_display_path(path)}")
    for path in result.skipped:
        console.print(f"[dim]Kept existing:[/] {_display_path(path)}")

    if not result.written and result.skipped:
        console.print(
            "[yellow]Nothing new written — all draft assets already exist.[/]"
        )

    console.print(
        "\n[dim]Next steps:[/]\n"
        f"  [green]careeros career review {result.job_dir}[/]\n"
        f"  [green]careeros career rebuild {result.job_dir}[/]\n"
        f"  [green]careeros career site preview {brief.target_rel_path}[/]"
    )


@app.command("review")
def career_review(
    job_dir: Annotated[
        Path,
        typer.Argument(
            help="Job application directory (e.g. db/jobs/Exactera/Lead-Data-Platform-Engineer)."
        ),
    ],
    docx: Annotated[
        bool,
        typer.Option(
            "--docx", help="Export markdown files to DOCX for editing in Word."
        ),
    ] = True,
    import_docx: Annotated[
        bool,
        typer.Option(
            "--import-docx", help="Import edited DOCX files back to markdown."
        ),
    ] = False,
) -> None:
    """Export application docs to Word (DOCX) for manual review and editing.

    Run this before editing to get DOCX copies of resume.md and cover_letter.md.
    Edit in Word, Google Docs, or LibreOffice, then run `rebuild` to regenerate
    all derived files (HTML, PDF, site).

    \b
    Workflow:
      1. careeros career review db/jobs/Exactera/Lead-Data-Platform-Engineer
         → creates resume.docx and cover_letter.docx
      2. Edit the .docx files in Word / Google Docs / LibreOffice
      3. careeros career rebuild db/jobs/Exactera/Lead-Data-Platform-Engineer
         → imports .docx edits, regenerates HTML, PDF, and site
    """

    resolved = job_dir.expanduser().resolve()
    if not resolved.is_dir():
        console.print(f"[red]Directory not found:[/] {job_dir}")
        raise typer.Exit(1)

    docs = find_editable_docs(resolved)
    if not docs:
        console.print(f"[yellow]No editable documents found in:[/] {resolved}")
        raise typer.Exit(1)

    if import_docx:
        # Import DOCX → markdown.
        imported = 0
        for md_path in docs:
            docx_path = md_path.with_suffix(".docx")
            if not docx_path.exists():
                continue
            try:
                import_from_docx(docx_path, md_path)
                console.print(f"[green]Imported:[/] {docx_path.name} → {md_path.name}")
                imported += 1
            except ImportError as exc:
                console.print(f"[red]{exc}[/]")
                raise typer.Exit(1) from None
            except Exception as exc:
                console.print(f"[red]Import failed for {docx_path.name}:[/] {exc}")
        if imported == 0:
            console.print("[yellow]No .docx files found to import.[/]")
        return

    if docx:
        # Export markdown → DOCX.
        for md_path in docs:
            try:
                docx_path = export_to_docx(md_path)
                console.print(f"[green]Exported:[/] {md_path.name} → {docx_path.name}")
            except ImportError as exc:
                console.print(f"[red]{exc}[/]")
                raise typer.Exit(1) from None
            except Exception as exc:
                console.print(f"[red]Export failed for {md_path.name}:[/] {exc}")

        console.print(
            "\n[dim]Edit the .docx files, then run:[/]\n"
            f"  [green]careeros career rebuild {job_dir}[/]"
        )


@app.command("rebuild")
def career_rebuild(
    job_dir: Annotated[
        Path,
        typer.Argument(help="Job application directory to rebuild."),
    ],
    site: Annotated[
        bool,
        typer.Option("--site/--no-site", help="Regenerate the portfolio site."),
    ] = True,
    auto_import: Annotated[
        bool,
        typer.Option(
            "--auto-import/--no-auto-import",
            help="Auto-import .docx files newer than their .md counterparts.",
        ),
    ] = True,
    posting: Annotated[
        Path | None,
        typer.Option(
            "--posting", help="Path to posting.md (auto-detected if omitted)."
        ),
    ] = None,
    deploy: Annotated[
        bool,
        typer.Option("--deploy", help="Deploy the site after rebuilding."),
    ] = False,
    db: DB_OPT = None,
) -> None:
    """Rebuild all derived files from edited markdown sources.

    Regenerates HTML, PDF, and (optionally) the portfolio site from
    resume.md and cover_letter.md.  If .docx files are present and
    newer than their .md counterparts, they are auto-imported first.

    \b
    What gets rebuilt:
      resume.md      → resume.html + resume.pdf
      cover_letter.md → cover_letter.html + cover_letter.pdf
      posting.md      → site/index.html + site/resume.pdf
    """

    resolved = job_dir.expanduser().resolve()
    if not resolved.is_dir():
        console.print(f"[red]Directory not found:[/] {job_dir}")
        raise typer.Exit(1)

    result = rebuild_application(
        resolved,
        import_docx=auto_import,
        generate_site=site,
        posting_path=posting,
        db=db,
    )

    # Report imported DOCX files.
    for docx_file in result.imported_docx:
        console.print(f"[cyan]Auto-imported:[/] {docx_file.name} → .md")

    # Report exported files.
    for path in result.exported:
        console.print(f"[green]Rebuilt:[/] {path.name}")

    if result.site_path:
        console.print(f"[green]Site rebuilt:[/] {result.site_path}")

    # Report errors.
    for error in result.errors:
        console.print(f"[yellow]Warning:[/] {error}")

    if not result.exported and not result.site_path:
        console.print(
            "[yellow]Nothing to rebuild — no resume.md or cover_letter.md found.[/]"
        )
        return

    if deploy and result.site_path:
        console.print("\n[dim]Deploying site...[/]")
        from .site.cli import site_deploy

        posting_resolved = posting or _find_posting(resolved)
        if posting_resolved:
            site_deploy(
                posting_path=posting_resolved,
                no_generate=True,
                db=db,
            )
        else:
            console.print("[yellow]Cannot deploy — no posting.md found.[/]")
    elif not deploy and result.site_path:
        console.print(
            f"\n[dim]Preview:[/] file://{result.site_path}\n"
            f"[dim]Deploy with:[/]  [green]careeros career rebuild {job_dir} --deploy[/]"
        )


def _find_posting(job_dir: Path) -> Path | None:
    """Locate posting.md in the job directory or its parent."""
    for candidate in (job_dir / "posting.md", job_dir.parent / "posting.md"):
        if candidate.exists():
            return candidate
    return None


def _display_path(path: Path) -> str:
    """Return a stable, user-friendly path string for console output."""
    resolved = path.expanduser().resolve()
    try:
        return str(resolved.relative_to(Path.cwd()))
    except ValueError:
        return str(resolved)
