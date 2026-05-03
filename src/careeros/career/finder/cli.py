"""CLI commands for the job finder."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from ..parser import scan_documents
from ..store import CareerStore
from .config import load_config
from .dedup import deduplicate
from .filter import filter_jobs
from .models import FinderConfig, ScoredJob, SearchRun, SourceConfig
from .profile import build_profile_query
from .sources.base import SourceError, get_source, list_sources
from .state import load_state, record_search_run
from .url_import import collect_job_urls, import_job_posting
from .writer import write_discovered_jobs

app = typer.Typer(
    name="find",
    help="Discover and score job postings from public ATS boards.",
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


@app.command("search")
def find_search(
    root: ROOT_OPT = Path("db"),
    db: DB_OPT = None,
    sources: Annotated[
        str,
        typer.Option(
            "--sources", help="Comma-separated source names (override config)."
        ),
    ] = "",
    min_relevance: Annotated[
        float,
        typer.Option("--min-relevance", help="Minimum relevance score (0.0–1.0)."),
    ] = 0.0,
    limit: Annotated[
        int,
        typer.Option("--limit", "-n", help="Max results per source."),
    ] = 0,
    keywords: Annotated[
        str,
        typer.Option("--keywords", help="Additional search terms (comma-separated)."),
    ] = "",
    location: Annotated[
        str,
        typer.Option("--location", help="Location filter."),
    ] = "",
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show results without saving."),
    ] = False,
    no_ingest: Annotated[
        bool,
        typer.Option("--no-ingest", help="Skip auto-ingest after saving."),
    ] = False,
) -> None:
    """Query public ATS boards, score against profile, dedup, and save."""
    config = load_config()

    # Apply CLI overrides.
    if min_relevance > 0:
        config = FinderConfig(
            sources=config.sources,
            min_relevance=min_relevance,
            max_results_per_source=limit
            if limit > 0
            else config.max_results_per_source,
            location=location or config.location,
            remote_ok=config.remote_ok,
            keywords_override=config.keywords_override,
        )
    if limit > 0 and min_relevance == 0:
        config = FinderConfig(
            sources=config.sources,
            min_relevance=config.min_relevance,
            max_results_per_source=limit,
            location=location or config.location,
            remote_ok=config.remote_ok,
            keywords_override=config.keywords_override,
        )

    extra_terms = (
        [k.strip() for k in keywords.split(",") if k.strip()] if keywords else []
    )
    if config.keywords_override:
        extra_terms.extend(config.keywords_override)

    # Determine which sources to query.
    source_override = (
        [s.strip() for s in sources.split(",") if s.strip()] if sources else []
    )
    source_configs = _resolve_sources(config, source_override)

    if not source_configs:
        console.print(
            "[yellow]No sources configured. Run `careeros career find configure`.[/]"
        )
        raise typer.Exit(1)

    # Build profile query.
    store = CareerStore(db)
    profile = build_profile_query(store, extra_terms=extra_terms or None)
    console.print(
        f"[dim]Profile:[/] {len(profile.terms)} terms, "
        f"{len(profile.titles)} titles, {len(profile.skills)} skills"
    )

    # Query each source.
    from .models import DiscoveredJob

    all_discovered: list[DiscoveredJob] = []
    sources_queried: list[str] = []

    for src_cfg in source_configs:
        try:
            source = get_source(src_cfg.name)
        except SourceError as exc:
            console.print(f"[yellow]{exc}[/]")
            continue

        console.print(f"[dim]Querying {src_cfg.name}...[/]")
        try:
            discovered = source.search(src_cfg, config)
        except SourceError as exc:
            console.print(f"[red]{src_cfg.name} error:[/] {exc}")
            continue

        all_discovered.extend(discovered)
        sources_queried.append(src_cfg.name)
        console.print(f"  [green]{len(discovered)}[/] listings from {src_cfg.name}")

    if not all_discovered:
        console.print("[yellow]No jobs found from any source.[/]")
        store.close()
        return

    # Score and filter.
    scored = filter_jobs(all_discovered, profile, min_relevance=config.min_relevance)
    console.print(
        f"[dim]Filtered:[/] {len(scored)}/{len(all_discovered)} "
        f"above {config.min_relevance} relevance"
    )

    if not scored:
        console.print("[yellow]No jobs matched your profile above the threshold.[/]")
        store.close()
        return

    # Dedup.
    new_jobs, dupes = deduplicate(scored, store)
    if dupes:
        console.print(f"[dim]Skipped {len(dupes)} duplicate(s)[/]")

    if not new_jobs:
        console.print("[green]No new jobs to save — all already in catalog.[/]")
        store.close()
        return

    # Print results table.
    _print_results_table(new_jobs, dry_run=dry_run)

    if dry_run:
        console.print(f"\n[dim]Dry run — {len(new_jobs)} job(s) would be saved.[/]")
        store.close()
        return

    # Write to filesystem.
    written = write_discovered_jobs(new_jobs, root)
    console.print(f"[green]Saved {len(written)} job(s) to {root}/jobs/[/]")

    # Auto-ingest.
    if not no_ingest and written:
        console.print("[dim]Running ingest...[/]")
        documents = scan_documents(root)
        count = store.ingest_documents(documents)
        stats = store.stats()
        console.print(
            f"[green]Ingested[/] {count} document(s) — "
            f"{stats['documents']} total | "
            f"{stats['companies']} companies | "
            f"{stats['kinds']} kinds"
        )

    # Record state.
    run = SearchRun(
        run_id=str(uuid.uuid4())[:8],
        query_terms=profile.terms[:10],
        sources_queried=sources_queried,
        total_found=len(all_discovered),
        total_relevant=len(scored),
        total_saved=len(written),
        total_duplicates=len(dupes),
        finished_at=datetime.now(timezone.utc).isoformat(),
    )
    record_search_run(run)

    store.close()


@app.command("import-url")
def find_import_url(
    urls: Annotated[
        list[str] | None,
        typer.Argument(help="One or more job posting URLs to import."),
    ] = None,
    from_file: Annotated[
        Path | None,
        typer.Option(
            "--from-file",
            "-f",
            help="Read pasted URLs from a text, markdown, or yaml file.",
        ),
    ] = None,
    root: ROOT_OPT = Path("db"),
    db: DB_OPT = None,
    mode: Annotated[
        str,
        typer.Option("--mode", help="Write mode: skip, overwrite."),
    ] = "skip",
    min_relevance: Annotated[
        float,
        typer.Option(
            "--min-relevance",
            help="Only keep imported jobs at or above this relevance score.",
        ),
    ] = 0.0,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show extracted jobs without saving."),
    ] = False,
    stub_on_fail: Annotated[
        bool,
        typer.Option(
            "--stub-on-fail/--no-stub-on-fail",
            help="Create a review stub when full extraction fails.",
        ),
    ] = True,
    no_ingest: Annotated[
        bool,
        typer.Option("--no-ingest", help="Skip auto-ingest after saving."),
    ] = False,
) -> None:
    """Import job postings from ad-hoc URLs such as LinkedIn job links."""

    if mode not in ("skip", "overwrite"):
        console.print(f"[red]Invalid mode:[/] {mode}. Use 'skip' or 'overwrite'.")
        raise typer.Exit(1)

    if not urls and from_file is None:
        console.print("[red]Provide at least one URL or use --from-file.[/]")
        raise typer.Exit(1)

    if from_file is not None and not from_file.expanduser().exists():
        console.print(f"[red]File not found:[/] {from_file}")
        raise typer.Exit(1)

    try:
        candidates = collect_job_urls(urls or [], from_file=from_file)
    except SourceError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    if not candidates:
        console.print("[red]No URLs found to import.[/]")
        raise typer.Exit(1)

    store = CareerStore(db)
    documents = scan_documents(root)
    store.ingest_documents(documents)
    profile = build_profile_query(store)

    console.print(
        f"[dim]Importing {len(candidates)} URL(s)[/] with "
        f"{len(profile.terms)} profile terms"
    )

    discovered = []
    failures: list[tuple[str, str]] = []
    for url in candidates:
        try:
            discovered.append(import_job_posting(url, allow_stub=stub_on_fail))
        except SourceError as exc:
            failures.append((url, str(exc)))

    if not discovered:
        _print_import_failures(failures)
        store.close()
        raise typer.Exit(1)

    scored = filter_jobs(discovered, profile, min_relevance=min_relevance)
    if not scored:
        console.print(
            "[yellow]No imported jobs met the relevance threshold you set.[/]"
        )
        _print_import_failures(failures)
        store.close()
        return

    if mode == "skip":
        new_jobs, dupes = deduplicate(scored, store)
        if dupes:
            console.print(f"[dim]Skipped {len(dupes)} duplicate(s)[/]")
    else:
        new_jobs, dupes = scored, []

    if not new_jobs:
        console.print("[green]No new jobs to save — all already in catalog.[/]")
        _print_import_failures(failures)
        store.close()
        return

    _print_results_table(new_jobs, dry_run=dry_run)

    if dry_run:
        console.print(f"\n[dim]Dry run — {len(new_jobs)} job(s) would be saved.[/]")
        _print_import_failures(failures)
        store.close()
        return

    written = write_discovered_jobs(new_jobs, root, mode=mode)
    console.print(f"[green]Saved {len(written)} job(s) to {root}/jobs/[/]")

    if not no_ingest and written:
        console.print("[dim]Running ingest...[/]")
        documents = scan_documents(root)
        count = store.ingest_documents(documents)
        stats = store.stats()
        console.print(
            f"[green]Ingested[/] {count} document(s) — "
            f"{stats['documents']} total | "
            f"{stats['companies']} companies | "
            f"{stats['kinds']} kinds"
        )

    _print_import_failures(failures)
    store.close()


@app.command("profile")
def find_profile(
    root: ROOT_OPT = Path("db"),
    db: DB_OPT = None,
) -> None:
    """Show the extracted search profile from your career documents."""
    store = CareerStore(db)

    # Ensure docs are ingested.
    documents = scan_documents(root)
    store.ingest_documents(documents)

    profile = build_profile_query(store)
    store.close()

    console.print("[bold]Search Profile[/]\n")

    if profile.terms:
        console.print(
            f"[cyan]Keywords ({len(profile.terms)}):[/] {', '.join(profile.terms)}"
        )
    else:
        console.print(
            "[yellow]No keywords extracted. Add profile docs to db/<owner>/.[/]"
        )

    if profile.titles:
        console.print(
            f"[cyan]Titles ({len(profile.titles)}):[/] {', '.join(profile.titles)}"
        )

    if profile.skills:
        console.print(
            f"[cyan]Skills ({len(profile.skills)}):[/] {', '.join(profile.skills)}"
        )

    if profile.companies:
        console.print(
            f"[cyan]Target Companies ({len(profile.companies)}):[/] "
            f"{', '.join(profile.companies)}"
        )


@app.command("sources")
def find_sources() -> None:
    """List available and configured sources."""
    config = load_config()
    registry = list_sources()

    table = Table(title="Job Board Sources", show_lines=False)
    table.add_column("Source", style="cyan")
    table.add_column("Registered")
    table.add_column("Configured")
    table.add_column("Enabled")
    table.add_column("Validation")

    configured_map = {s.name: s for s in config.sources}

    for name, source in sorted(registry.items()):
        cfg = configured_map.get(name)
        registered = "[green]yes[/]"
        configured = "[green]yes[/]" if cfg else "[dim]no[/]"
        enabled = "[green]yes[/]" if cfg and cfg.enabled else "[dim]no[/]"
        errors = source.validate_config(cfg) if cfg else ["not configured"]
        validation = "[green]ok[/]" if not errors else f"[yellow]{'; '.join(errors)}[/]"
        table.add_row(name, registered, configured, enabled, validation)

    console.print(table)


@app.command("history")
def find_history() -> None:
    """Show recent finder search run history."""
    state = load_state()
    history = state.get("search_history", [])

    if not history:
        console.print("[dim]No search history yet.[/]")
        return

    table = Table(title="Search History", show_lines=False)
    table.add_column("Run", width=8)
    table.add_column("Date", width=20)
    table.add_column("Sources")
    table.add_column("Found", justify="right")
    table.add_column("Relevant", justify="right")
    table.add_column("Saved", justify="right")
    table.add_column("Dupes", justify="right")

    for entry in reversed(history[-10:]):
        table.add_row(
            str(entry.get("run_id", "?")),
            str(entry.get("date", "?"))[:19],
            ", ".join(entry.get("sources", [])),
            str(entry.get("found", 0)),
            str(entry.get("relevant", 0)),
            str(entry.get("saved", 0)),
            str(entry.get("duplicates", 0)),
        )

    console.print(table)


@app.command("configure")
def find_configure() -> None:
    """Print setup instructions for configuring job board sources."""
    console.print(_CONFIGURE_GUIDE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve_sources(config: FinderConfig, override: list[str]) -> list[SourceConfig]:
    """Build the list of source configs to query."""
    if override:
        # Match overrides against configured sources or create minimal configs.
        cfg_map = {s.name: s for s in config.sources}
        result: list[SourceConfig] = []
        for name in override:
            if name in cfg_map:
                result.append(cfg_map[name])
            else:
                result.append(SourceConfig(name=name))
        return result

    return [s for s in config.sources if s.enabled]


def _print_results_table(scored_jobs: list[ScoredJob], *, dry_run: bool) -> None:
    label = "Discovered Jobs (dry run)" if dry_run else "Discovered Jobs"
    table = Table(title=label, show_lines=False)
    table.add_column("Score", width=6, justify="right")
    table.add_column("Title", width=36)
    table.add_column("Company", width=18)
    table.add_column("Location", width=18)
    table.add_column("Matched Terms")

    for scored in scored_jobs:
        table.add_row(
            f"{scored.relevance_score:.2f}",
            scored.job.title,
            scored.job.company,
            scored.job.location,
            ", ".join(scored.matched_terms[:5]),
        )

    console.print(table)


def _print_import_failures(failures: list[tuple[str, str]]) -> None:
    if not failures:
        return

    console.print("\n[yellow]Some URLs could not be imported:[/]")
    for url, error in failures:
        console.print(f"  - {url}")
        console.print(f"    [dim]{error}[/]")


_CONFIGURE_GUIDE = """[bold]Job Finder Configuration[/]

Create [cyan]~/.careeros/career/finder.toml[/] with your target company boards:

[dim]# ~/.careeros/career/finder.toml[/]

[green][finder][/]
min_relevance = 0.3
max_results_per_source = 25
remote_ok = true

[green][sources.greenhouse][/]
enabled = true
boards = ["airbnb", "stripe", "notion"]

[green][sources.lever][/]
enabled = true
companies = ["netflix", "figma"]

[green][sources.ashby][/]
enabled = true
boards = ["linear", "ramp"]

[bold]Finding board tokens:[/]
  Greenhouse: company career page URL contains the board token
    e.g. boards.greenhouse.io/[cyan]airbnb[/]/jobs → board = "airbnb"
  Lever: career page URL contains the company slug
    e.g. jobs.lever.co/[cyan]netflix[/] → company = "netflix"
  Ashby: career page URL contains the board name
    e.g. jobs.ashbyhq.com/[cyan]linear[/] → board = "linear"

Then run: [green]careeros career find search[/]
"""
