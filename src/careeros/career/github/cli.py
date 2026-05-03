"""CLI commands for GitHub profile integration."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from careeros.config import load as load_careeros_config
from careeros.config import owner_dir

from ..parser import scan_documents
from ..store import CareerStore
from .client import GitHubClient
from .config import load_config
from .export_parser import parse_github_export
from .git_scanner import discover_local_repos, scan_all_repos
from .mapper import enrich_repos, map_profile, merge_profile
from .state import load_state, record_import

logger = logging.getLogger(__name__)

app = typer.Typer(
    name="github",
    help="Import and manage GitHub profile data.",
    no_args_is_help=True,
)
console = Console()


@app.command("fetch")
def github_fetch(
    export_path: Annotated[
        Path | None,
        typer.Option(help="GitHub data export ZIP/tar.gz"),
    ] = None,
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite path override."),
    ] = None,
    mode: Annotated[
        str,
        typer.Option(help="skip or overwrite"),
    ] = "skip",
    no_ingest: Annotated[
        bool,
        typer.Option("--no-ingest", help="Skip auto-ingest"),
    ] = False,
    no_enrich: Annotated[
        bool,
        typer.Option("--no-enrich", help="Skip API enrichment"),
    ] = False,
    since: Annotated[
        str | None,
        typer.Option(help="Git log commits since ISO date"),
    ] = None,
) -> None:
    """Import GitHub data from export + local repos + API enrichment."""

    if mode not in ("skip", "overwrite"):
        console.print(f"[red]Invalid mode:[/] {mode}. Use 'skip' or 'overwrite'.")
        raise typer.Exit(1)

    # 1. Load config
    config = load_config()

    # 2. Resolve export_path (arg > config > error)
    resolved_export: Path | None = None
    if export_path is not None:
        resolved_export = export_path.expanduser().resolve()
    elif config.export_path:
        resolved_export = Path(config.export_path).expanduser().resolve()

    if resolved_export is None or not resolved_export.exists():
        if resolved_export is not None:
            console.print(f"[red]Export file not found:[/] {resolved_export}")
        else:
            console.print(
                "[yellow]No GitHub data export found.[/]\n"
                "Request your export at: https://github.com/settings/admin\n"
                "Then run: [green]careeros career github fetch "
                "--export-path ~/Downloads/github-export.tar.gz[/]"
            )
        raise typer.Exit(1)

    # 3. Parse export archive
    console.print(f"[dim]Parsing GitHub export:[/] {resolved_export.name}")
    export_profile = parse_github_export(resolved_export)
    console.print(
        f"[green]Parsed:[/] {export_profile.name or export_profile.username} -- "
        f"{len(export_profile.repos)} repos, "
        f"{len(export_profile.contributions)} contributions, "
        f"{len(export_profile.starred_repos)} stars"
    )

    # 4. Discover + scan local repos
    search_dirs = [Path(d).expanduser() for d in config.repos_dirs]
    repo_names = [r.name for r in export_profile.repos]
    console.print(f"[dim]Scanning local repos in {len(search_dirs)} dir(s)...[/]")
    local_repos = discover_local_repos(repo_names, search_dirs)
    console.print(
        f"[green]Found[/] {len(local_repos)} local clone(s) "
        f"of {len(repo_names)} repo(s)"
    )

    commits = scan_all_repos(
        local_repos,
        username=export_profile.username or config.username,
        max_per_repo=config.max_commits_per_repo,
        since=since,
    )
    console.print(f"[green]Scanned[/] {len(commits)} commit(s)")

    # 5. Merge into unified profile
    profile = merge_profile(export_profile, commits, local_repos)

    # 6. API enrichment (unless --no-enrich)
    state = load_state()
    etags: dict[str, str] = state.get("etags", {})

    if not no_enrich:
        console.print("[dim]Enriching repos via API...[/]")
        client: GitHubClient | None
        try:
            client = GitHubClient(config=config)
            if not client.authenticated:
                console.print("[yellow]No API token found; skipping enrichment.[/]")
                client = None
        except Exception:
            client = None

        enriched_repos, etags = enrich_repos(client, profile.repos, etags)
        from dataclasses import replace

        profile = replace(profile, repos=enriched_repos)

        enriched_count = sum(1 for r in enriched_repos if r.languages or r.topics)
        console.print(
            f"[green]Enriched[/] {enriched_count} repo(s) with language/topic data"
        )

    # 7. Map to markdown
    console.print(f"[dim]Writing markdown to {owner_dir(root)}/github/...[/]")
    written = map_profile(profile, root, mode=mode)

    if not written:
        console.print("[yellow]No new files written (all exist, mode=skip).[/]")
    else:
        _print_fetch_summary(written, root)

    # 8. Auto-ingest (unless --no-ingest)
    if not no_ingest and written:
        console.print("[dim]Running ingest...[/]")
        documents = scan_documents(root)
        store = CareerStore(db)
        count = store.ingest_documents(documents)
        stats = store.stats()
        store.close()
        console.print(
            f"[green]Ingested[/] {count} document(s) -- "
            f"{stats['documents']} total | "
            f"{stats['companies']} companies | "
            f"{stats['kinds']} kinds"
        )

    # 9. Record state
    if written:
        record_import(
            export_path=str(resolved_export),
            repos_scanned=len(local_repos),
            commits_parsed=len(commits),
            files_written=len(written),
            etags=etags,
        )

    # 10. Summary
    console.print(
        f"\n[bold green]Done.[/] "
        f"{len(written)} file(s) written, "
        f"{len(profile.repos)} repo(s), "
        f"{len(commits)} commit(s)"
    )


# ---------------------------------------------------------------------------
# Placeholder commands for future tasks
# ---------------------------------------------------------------------------


@app.command("story")
def github_story(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    mode: Annotated[
        str,
        typer.Option(help="skip or overwrite"),
    ] = "skip",
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Custom output path."),
    ] = None,
) -> None:
    """Generate developer story narrative from GitHub data."""
    from .analyzer import analyze_developer
    from .story import generate_story, write_story
    from .techstack import load_profile_from_snapshot

    try:
        profile = load_profile_from_snapshot(root)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    console.print(
        f"[dim]Analyzing {len(profile.repos)} repos, "
        f"{len(profile.commits)} commits...[/]"
    )
    analysis = analyze_developer(profile)
    story_md = generate_story(analysis, profile)

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(story_md, encoding="utf-8")
        written = output
    else:
        written = write_story(story_md, root, mode=mode)

    if written is None:
        console.print(
            "[yellow]Developer story already exists (mode=skip).[/]\n"
            "Use [green]--mode overwrite[/] to replace."
        )
    else:
        console.print(f"[green]Developer story written:[/] {written}")


@app.command("timeline")
def github_timeline(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output HTML file path."),
    ] = Path("documentation/assets/static-sites/github-timeline.html"),
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open in browser after generating."),
    ] = False,
) -> None:
    """Generate interactive timeline visualization."""
    from .timeline import (
        build_timeline_events,
        load_profile_from_snapshot,
        render_timeline,
    )

    profile = load_profile_from_snapshot(root)
    if profile is None:
        console.print(
            "[red]No GitHub profile data found.[/]\n"
            "Run [green]careeros career github fetch[/] first."
        )
        raise typer.Exit(1)

    events = build_timeline_events(profile)
    console.print(f"[dim]Built {len(events)} timeline event(s)[/]")

    out_path = render_timeline(
        events,
        username=profile.username or profile.name or "Developer",
        output_dir=output,
    )
    console.print(f"[green]Timeline written:[/] {out_path}")

    if open_browser:
        import webbrowser

        webbrowser.open(out_path.as_uri())


@app.command("techstack")
def github_techstack(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output HTML file path.",
        ),
    ] = Path("documentation/assets/static-sites/github-techstack.html"),
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open in browser after generating."),
    ] = False,
) -> None:
    """Generate tech stack visualization."""
    from .techstack import (
        extract_tech_stack,
        load_profile_from_snapshot,
        render_techstack,
    )

    try:
        profile = load_profile_from_snapshot(root)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    console.print(f"[dim]Extracting tech stack from {len(profile.repos)} repo(s)...[/]")
    items = extract_tech_stack(profile)

    if not items:
        console.print("[yellow]No technologies found in profile data.[/]")
        raise typer.Exit(1)

    out_path = render_techstack(items, profile.username, output)
    categories = len({t.category for t in items})

    console.print(
        f"[green]Tech stack written:[/] {out_path}\n"
        f"  {len(items)} technologies across {categories} categories"
    )

    if open_browser:
        import webbrowser

        webbrowser.open(out_path.resolve().as_uri())


@app.command("profile")
def github_profile(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output README.md path."),
    ] = Path("documentation/assets/static-sites/github-readme.md"),
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open in browser after generating."),
    ] = False,
) -> None:
    """Analyze profile signals and generate README.md."""
    from .analyzer import analyze_developer
    from .profile import assess_profile, generate_readme, write_readme
    from .techstack import load_profile_from_snapshot

    try:
        profile = load_profile_from_snapshot(root)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    # Assess
    assessment = assess_profile(profile)
    console.print(f"[dim]Profile score:[/] [bold]{assessment.overall_score}/100[/]")

    if assessment.top_strengths:
        console.print("[green]Strengths:[/]")
        for s in assessment.top_strengths[:3]:
            console.print(f"  + {s}")

    if assessment.critical_gaps:
        console.print("[yellow]Gaps:[/]")
        for g in assessment.critical_gaps[:3]:
            console.print(f"  - {g}")

    # Analyze for richer README content
    analysis = analyze_developer(profile)

    # Generate and write
    readme_content = generate_readme(profile, assessment, analysis)
    out_path = write_readme(readme_content, output)
    console.print(f"[green]README written:[/] {out_path}")

    if open_browser:
        import webbrowser

        webbrowser.open(out_path.as_uri())


@app.command("recommend")
def github_recommend(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    category: Annotated[
        str | None,
        typer.Option(
            "--category",
            help="Filter: signal, visibility, project, community",
        ),
    ] = None,
    priority: Annotated[
        str | None,
        typer.Option("--priority", help="Filter: high, medium, low"),
    ] = None,
    write: Annotated[
        bool,
        typer.Option(
            "--write",
            help="Write recommendations to db/<owner>/github/recommendations.md",
        ),
    ] = False,
    fmt: Annotated[
        str,
        typer.Option("--format", help="Output: table or markdown"),
    ] = "table",
) -> None:
    """Generate profile improvement recommendations."""
    from .analyzer import analyze_developer
    from .profile import assess_profile
    from .recommend import (
        build_recommendations,
        render_recommendations_markdown,
    )
    from .techstack import load_profile_from_snapshot

    # 1. Load profile from snapshot
    try:
        profile = load_profile_from_snapshot(root)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    # 2. Run analyze_developer for DeveloperAnalysis
    console.print(
        f"[dim]Analyzing {len(profile.repos)} repos, "
        f"{len(profile.commits)} commits...[/]"
    )
    analysis = analyze_developer(profile)

    # 3. Run assess_profile for ProfileAssessment
    assessment = assess_profile(profile)

    # 4. Run build_recommendations
    rec_set = build_recommendations(profile, assessment, analysis)

    # 5. Filter by category/priority if specified
    valid_categories = {"signal", "visibility", "project", "community"}
    if category and category not in valid_categories:
        console.print(
            f"[red]Invalid category:[/] {category}. "
            f"Choose from: {', '.join(sorted(valid_categories))}"
        )
        raise typer.Exit(1)

    valid_priorities = {"high", "medium", "low"}
    if priority and priority not in valid_priorities:
        console.print(
            f"[red]Invalid priority:[/] {priority}. "
            f"Choose from: {', '.join(sorted(valid_priorities))}"
        )
        raise typer.Exit(1)

    filtered_categories: dict[str, list] = {}
    for cat, recs in rec_set.categories.items():
        if category and cat != category:
            continue
        filtered = recs
        if priority:
            filtered = [r for r in filtered if r.priority == priority]
        if filtered:
            filtered_categories[cat] = filtered

    from dataclasses import replace

    filtered_set = replace(
        rec_set,
        categories=filtered_categories,
    )

    # 6. Display as rich table or markdown
    if fmt == "markdown":
        md = render_recommendations_markdown(filtered_set)
        console.print(md)
    else:
        _print_recommendation_table(filtered_set)

    # 7. Write to filesystem if --write
    if write:
        md_content = render_recommendations_markdown(filtered_set)
        out_path = owner_dir(root) / "github" / "recommendations.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_content, encoding="utf-8")
        console.print(f"[green]Recommendations written:[/] {out_path}")


@app.command("manage")
def github_manage(
    root: Annotated[
        Path,
        typer.Option("--root", help="Root db directory."),
    ] = Path("db"),
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Actually execute changes (default: dry-run)."),
    ] = False,
    action_type: Annotated[
        str | None,
        typer.Option("--action-type", help="Filter: pin, star, follow"),
    ] = None,
) -> None:
    """Plan and execute profile optimizations. Dry-run by default."""
    from .manager import execute_plan, plan_profile_updates
    from .profile import assess_profile
    from .techstack import load_profile_from_snapshot

    # 1. Load profile
    try:
        profile = load_profile_from_snapshot(root)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc

    # 2. Run assessment
    assessment = assess_profile(profile)
    console.print(f"[dim]Profile score:[/] [bold]{assessment.overall_score}/100[/]")

    # 3. Generate plan
    plan = plan_profile_updates(profile, assessment)

    # 4. Filter by action type if requested
    actions = plan.actions
    if action_type:
        valid_types = {"pin", "unpin", "star", "unstar", "follow", "unfollow"}
        if action_type not in valid_types:
            console.print(
                f"[red]Invalid action type:[/] {action_type}. "
                f"Choose from: {', '.join(sorted(valid_types))}"
            )
            raise typer.Exit(1)
        actions = [a for a in actions if a.action == action_type]

    if not actions:
        console.print("[green]No actions recommended -- profile looks good![/]")
        return

    # 5. Display plan table
    table = Table(
        title="Profile Management Plan" + (" [dim](DRY-RUN)[/]" if not apply else ""),
        show_lines=False,
    )
    table.add_column("Priority", style="bold")
    table.add_column("Action", style="cyan")
    table.add_column("Target")
    table.add_column("Reason", max_width=50)

    priority_colors = {"high": "red", "medium": "yellow", "low": "dim"}
    for action in actions:
        color = priority_colors.get(action.priority, "")
        table.add_row(
            f"[{color}]{action.priority}[/{color}]",
            action.action,
            action.target,
            action.reason,
        )
    console.print(table)
    console.print(f"\n[dim]{len(actions)} action(s) planned.[/]")

    # 6. Execute if --apply
    if apply:
        console.print("\n[bold yellow]Executing plan...[/]")
        client = GitHubClient(config=load_config())
        if not client.authenticated:
            console.print(
                "[red]No API token found.[/] Set GITHUB_TOKEN or run 'gh auth login'."
            )
            raise typer.Exit(1)

        from .models import ManagePlan

        filtered_plan = ManagePlan(actions=actions, assessment=assessment)
        results = execute_plan(client, filtered_plan, dry_run=False)

        success_count = sum(1 for _, ok in results if ok)
        fail_count = len(results) - success_count
        console.print(
            f"\n[bold green]{success_count} succeeded[/], "
            f"[bold red]{fail_count} failed[/]"
        )
    else:
        console.print(
            "\n[dim]This was a dry run. Add [bold]--apply[/bold] to execute changes.[/]"
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _print_fetch_summary(written: list[Path], root: Path) -> None:
    """Print a Rich table summarizing written files by kind."""
    kind_counts: Counter[str] = Counter()
    resolved_root = root.expanduser().resolve()

    for path in written:
        try:
            rel = path.relative_to(resolved_root)
            parts = rel.parts
        except ValueError:
            kind_counts["other"] += 1
            continue

        owner_slug = load_careeros_config().owner.slug
        if len(parts) >= 3 and parts[0] == owner_slug and parts[1] == "github":
            section = parts[2]
            kind_map: dict[str, str] = {
                "repos": "project",
                "contributions": "contribution",
                "raw": "raw snapshot",
            }
            if section == "profile.md":
                kind_counts["profile"] += 1
            elif section == "commit-log.md":
                kind_counts["commit summary"] += 1
            else:
                kind_counts[kind_map.get(section, "other")] += 1
        else:
            kind_counts["other"] += 1

    table = Table(title="GitHub Fetch Summary", show_lines=False)
    table.add_column("Document Kind", style="cyan")
    table.add_column("Files Written", justify="right")

    for kind, count in sorted(kind_counts.items()):
        table.add_row(kind, str(count))
    table.add_row("[bold]Total[/]", f"[bold]{len(written)}[/]")

    console.print(table)


def _print_recommendation_table(rec_set: object) -> None:
    """Print recommendations as a Rich table with color-coded priorities."""
    from .models import RecommendationSet

    if not isinstance(rec_set, RecommendationSet):
        return

    table = Table(title="GitHub Profile Recommendations", show_lines=False)
    table.add_column("Priority", style="bold")
    table.add_column("Category", style="cyan")
    table.add_column("Action")
    table.add_column("Title", max_width=50)
    table.add_column("Effort")

    priority_colors = {"high": "red", "medium": "yellow", "low": "green"}

    total = 0
    for _cat, recs in rec_set.categories.items():
        for rec in recs:
            color = priority_colors.get(rec.priority, "")
            table.add_row(
                f"[{color}]{rec.priority}[/{color}]",
                rec.category,
                rec.action,
                rec.title,
                rec.effort,
            )
            total += 1

    console.print(table)
    console.print(f"\n[dim]{total} recommendation(s) total.[/]")
