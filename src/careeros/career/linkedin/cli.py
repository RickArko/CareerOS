"""CLI commands for LinkedIn profile integration."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from careeros.config import load as load_careeros_config

from ..parser import scan_documents
from ..store import CareerStore
from .compare import compare_profiles, render_comparison_markdown
from .mapper import map_profile
from .parser import parse_linkedin_export
from .recommend import generate_recommendations, render_recommendations_markdown
from .state import load_state, record_import


def _owner_slug() -> str:
    return load_careeros_config().owner.slug


app = typer.Typer(
    name="linkedin",
    help="Import and manage LinkedIn profile data.",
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


@app.command("import")
def linkedin_import(
    zip_path: Annotated[
        Path,
        typer.Argument(help="Path to LinkedIn data export ZIP file."),
    ],
    root: ROOT_OPT = Path("db"),
    mode: Annotated[
        str,
        typer.Option(
            "--mode",
            help="Import mode: skip (keep existing), overwrite.",
        ),
    ] = "skip",
    no_ingest: Annotated[
        bool,
        typer.Option("--no-ingest", help="Skip auto-ingest after import."),
    ] = False,
    db: DB_OPT = None,
) -> None:
    """Parse a LinkedIn data export ZIP and write markdown to the db/ workspace."""

    if mode not in ("skip", "overwrite"):
        console.print(f"[red]Invalid mode:[/] {mode}. Use 'skip' or 'overwrite'.")
        raise typer.Exit(1)

    zip_resolved = zip_path.expanduser().resolve()
    if not zip_resolved.exists():
        console.print(f"[red]File not found:[/] {zip_path}")
        raise typer.Exit(1)

    console.print(f"[dim]Parsing LinkedIn export:[/] {zip_resolved.name}")
    profile = parse_linkedin_export(zip_resolved)

    console.print(
        f"[green]Parsed:[/] {profile.full_name} — "
        f"{len(profile.positions)} positions, "
        f"{len(profile.skills)} skills, "
        f"{len(profile.endorsements)} endorsements, "
        f"{len(profile.recommendations)} recommendations, "
        f"{len(profile.education)} education, "
        f"{len(profile.certifications)} certifications"
    )

    written = map_profile(profile, root, mode=mode)

    if not written:
        console.print("[yellow]No new files written (all exist, mode=skip).[/]")
    else:
        _print_import_summary(written, root)

    if written:
        record_import(zip_resolved, len(written))

    if not no_ingest and written:
        console.print("[dim]Running ingest...[/]")
        documents = scan_documents(root)
        store = CareerStore(db)
        count = store.ingest_documents(documents)
        stats = store.stats()
        store.close()
        console.print(
            f"[green]Ingested[/] {count} document(s) — "
            f"{stats['documents']} total | "
            f"{stats['companies']} companies | "
            f"{stats['kinds']} kinds"
        )


@app.command("compare")
def linkedin_compare(
    zip_path: Annotated[
        Path,
        typer.Argument(help="Path to LinkedIn data export ZIP file."),
    ],
    root: ROOT_OPT = Path("db"),
    write: Annotated[
        Path | None,
        typer.Option("--write", help="Write comparison report to markdown."),
    ] = None,
    db: DB_OPT = None,
) -> None:
    """Compare local CareerOS documents against a LinkedIn export."""

    zip_resolved = zip_path.expanduser().resolve()
    if not zip_resolved.exists():
        console.print(f"[red]File not found:[/] {zip_path}")
        raise typer.Exit(1)

    profile = parse_linkedin_export(zip_resolved)

    # Ensure docs are ingested so store has current data
    documents = scan_documents(root)
    store = CareerStore(db)
    store.ingest_documents(documents)

    comp = compare_profiles(store, profile)
    store.close()

    _print_comparison(comp)

    if write is not None:
        md = render_comparison_markdown(comp)
        write.parent.mkdir(parents=True, exist_ok=True)
        write.write_text(md, encoding="utf-8")
        console.print(f"\n[green]Report written:[/] {write}")


@app.command("recommend")
def linkedin_recommend(
    zip_path: Annotated[
        Path,
        typer.Argument(help="Path to LinkedIn data export ZIP file."),
    ],
    root: ROOT_OPT = Path("db"),
    write: Annotated[
        Path | None,
        typer.Option("--write", help="Write recommendations to markdown."),
    ] = None,
    priority: Annotated[
        str,
        typer.Option(
            "--priority", help="Filter by minimum priority: high, medium, low."
        ),
    ] = "low",
    db: DB_OPT = None,
) -> None:
    """Generate LinkedIn profile update recommendations from CareerOS content."""

    zip_resolved = zip_path.expanduser().resolve()
    if not zip_resolved.exists():
        console.print(f"[red]File not found:[/] {zip_path}")
        raise typer.Exit(1)

    if priority not in ("high", "medium", "low"):
        console.print(
            f"[red]Invalid priority:[/] {priority}. Use high, medium, or low."
        )
        raise typer.Exit(1)

    profile = parse_linkedin_export(zip_resolved)

    documents = scan_documents(root)
    store = CareerStore(db)
    store.ingest_documents(documents)

    comp = compare_profiles(store, profile)
    report = generate_recommendations(store, comp, profile, root)
    store.close()

    # Filter by priority
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    threshold = priority_rank[priority]
    filtered = [
        r
        for r in report.recommendations
        if priority_rank.get(r.priority, 3) <= threshold
    ]

    if not filtered:
        console.print(
            "[green]No recommendations — your LinkedIn profile looks aligned![/]"
        )
        return

    _print_recommendations(filtered)

    if write is not None:
        from .recommend import RecommendationReport

        md = render_recommendations_markdown(
            RecommendationReport(recommendations=filtered)
        )
        write.parent.mkdir(parents=True, exist_ok=True)
        write.write_text(md, encoding="utf-8")
        console.print(f"\n[green]Report written:[/] {write}")


@app.command("request")
def linkedin_request(
    formal: Annotated[
        bool,
        typer.Option("--formal", help="Output a formal DSAR letter."),
    ] = False,
) -> None:
    """Print instructions for requesting your LinkedIn data export."""

    state = load_state()
    if state.get("last_import_date"):
        console.print(
            f"[dim]Last import: {state['last_import_date'][:10]} "
            f"({state.get('last_files_written', '?')} files "
            f"from {Path(state.get('last_export_zip', '?')).name})[/]\n"
        )

    if formal:
        console.print(_DSAR_LETTER)
    else:
        console.print(_EXPORT_GUIDE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _print_recommendations(recs: list[object]) -> None:
    from .recommend import Recommendation

    _PRIORITY_STYLE = {"high": "red bold", "medium": "yellow", "low": "dim"}
    _PRIORITY_ICON = {"high": "[!]", "medium": "[~]", "low": "[.]"}

    # Group by section
    sections: dict[str, list[Recommendation]] = {}
    for r in recs:
        if not isinstance(r, Recommendation):
            continue
        sections.setdefault(r.section, []).append(r)

    high = sum(
        1 for r in recs if isinstance(r, Recommendation) and r.priority == "high"
    )
    med = sum(
        1 for r in recs if isinstance(r, Recommendation) and r.priority == "medium"
    )
    low = sum(1 for r in recs if isinstance(r, Recommendation) and r.priority == "low")
    console.print(
        f"\n[bold]Recommendations:[/] "
        f"[red]{high} high[/] | [yellow]{med} medium[/] | [dim]{low} low[/]"
    )

    for section, items in sections.items():
        table = Table(title=section, show_lines=False)
        table.add_column("P", width=3)
        table.add_column("Action", width=8)
        table.add_column("Suggestion")
        table.add_column("Source", style="dim", width=40)

        for r in items:
            style = _PRIORITY_STYLE.get(r.priority, "")
            icon = _PRIORITY_ICON.get(r.priority, "")
            table.add_row(
                f"[{style}]{icon}[/{style}]",
                r.action,
                r.suggestion,
                r.source_doc or "—",
            )
        console.print(table)


def _print_comparison(comp: object) -> None:
    from .compare import ProfileComparison

    if not isinstance(comp, ProfileComparison):
        return

    _STATUS_STYLE = {
        "match": "green",
        "local_only": "yellow",
        "linkedin_only": "red",
        "mismatch": "cyan",
    }

    # Summary
    console.print(
        f"\n[bold]Comparison Summary:[/] "
        f"[green]{comp.by_status('match')} match[/] | "
        f"[yellow]{comp.by_status('local_only')} local only[/] | "
        f"[red]{comp.by_status('linkedin_only')} LinkedIn only[/] | "
        f"[cyan]{comp.by_status('mismatch')} mismatch[/]"
    )

    # Profile fields
    if comp.profile_diffs:
        table = Table(title="Profile", show_lines=False)
        table.add_column("Field", style="bold", width=14)
        table.add_column("Local", width=36)
        table.add_column("LinkedIn", width=36)
        table.add_column("Status", width=14)
        for d in comp.profile_diffs:
            style = _STATUS_STYLE.get(d.status, "")
            table.add_row(
                d.field,
                d.local_value or "—",
                d.linkedin_value or "—",
                f"[{style}]{d.status}[/{style}]",
            )
        console.print(table)

    # Positions
    if comp.position_diffs:
        table = Table(title="Positions", show_lines=False)
        table.add_column("Company", width=20)
        table.add_column("Role", width=28)
        table.add_column("Status", width=14)
        table.add_column("Notes")
        for p in comp.position_diffs:
            style = _STATUS_STYLE.get(p.status, "")
            notes = ""
            if p.status == "match" and p.details:
                notes = "; ".join(
                    f"{d.field}: {d.local_value} ≠ {d.linkedin_value}"
                    for d in p.details
                )
            table.add_row(
                p.company,
                p.role,
                f"[{style}]{p.status}[/{style}]",
                notes,
            )
        console.print(table)

    # Skills
    if comp.skill_diffs:
        local_only = [d for d in comp.skill_diffs if d.status == "local_only"]
        li_only = [d for d in comp.skill_diffs if d.status == "linkedin_only"]
        matched = [d for d in comp.skill_diffs if d.status == "match"]

        table = Table(title="Skills", show_lines=False)
        table.add_column("Skill", width=28)
        table.add_column("Status", width=14)
        # Show non-matches first, then matches
        for d in local_only + li_only + matched:
            style = _STATUS_STYLE.get(d.status, "")
            table.add_row(d.field, f"[{style}]{d.status}[/{style}]")
        console.print(table)

    # Education
    if comp.education_diffs:
        table = Table(title="Education", show_lines=False)
        table.add_column("Institution", width=36)
        table.add_column("Status", width=14)
        for d in comp.education_diffs:
            style = _STATUS_STYLE.get(d.status, "")
            table.add_row(d.field, f"[{style}]{d.status}[/{style}]")
        console.print(table)


def _print_import_summary(written: list[Path], root: Path) -> None:
    kind_counts: Counter[str] = Counter()
    for path in written:
        try:
            rel = path.relative_to(root.expanduser().resolve())
            parts = rel.parts
        except ValueError:
            kind_counts["other"] += 1
            continue

        if len(parts) >= 2 and parts[0] == _owner_slug():
            section = parts[1]
            kind_map = {
                "experience": "experience",
                "skills": "skill",
                "stories": "story",
                "education": "education",
            }
            kind_counts[kind_map.get(section, "profile")] += 1
        else:
            kind_counts["other"] += 1

    table = Table(title="LinkedIn Import Summary", show_lines=False)
    table.add_column("Document Kind", style="cyan")
    table.add_column("Files Written", justify="right")

    for kind, count in sorted(kind_counts.items()):
        table.add_row(kind, str(count))
    table.add_row("[bold]Total[/]", f"[bold]{len(written)}[/]")

    console.print(table)


# ---------------------------------------------------------------------------
# Guide / letter text
# ---------------------------------------------------------------------------

_EXPORT_GUIDE = """[bold]How to Download Your LinkedIn Data[/]

[cyan]Step 1:[/] Go to LinkedIn Settings
  → Settings & Privacy → Data Privacy → Get a copy of your data

[cyan]Step 2:[/] Select data to download
  → Choose "Want something in particular?" for targeted export, or
  → Choose "Download larger data archive" for everything

[cyan]Step 3:[/] Request archive
  → LinkedIn will email you when the export is ready (usually 24-72 hours)

[cyan]Step 4:[/] Download the ZIP file
  → The archive contains CSV files for profile, positions, skills, etc.

[cyan]Step 5:[/] Import into CareerOS
  → [green]careeros career linkedin import /path/to/linkedin-export.zip[/]

[dim]LinkedIn's export is GDPR/CCPA compliant and follows their Terms of Service.
No API credentials or scraping required.[/]
"""

_DSAR_LETTER = """---
title: Data Subject Access Request — LinkedIn
kind: job_note
source: template
tags:
  - gdpr
  - dsar
  - linkedin
---
# Data Subject Access Request

To: LinkedIn Corporation / LinkedIn Ireland Unlimited Company
Data Protection Officer
1000 W Maude Avenue, Sunnyvale, CA 94085

Date: [INSERT DATE]

## Request

Dear Data Protection Officer,

Under Article 15 of the General Data Protection Regulation (GDPR) and/or the
California Consumer Privacy Act (CCPA), I am writing to request access to all
personal data that LinkedIn holds about me, including but not limited to:

1. Profile information and account data
2. Employment history and position data
3. Skills, endorsements, and recommendations
4. Education and certification records
5. Connection and network data
6. Messages and communications
7. Search history and browsing activity
8. Advertising and targeting data
9. Third-party data shared with or received from partners
10. Any inferences or derived data generated from my information

Please provide this data in a structured, commonly used, machine-readable format
(e.g., CSV or JSON) as required by Article 20 GDPR.

I request a response within 30 days as required by Article 12(3) GDPR.

Sincerely,
[YOUR NAME]
[YOUR EMAIL ADDRESS ASSOCIATED WITH LINKEDIN]
"""
