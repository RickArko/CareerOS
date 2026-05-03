"""CLI commands for local meetup and networking groups."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from .config import load_config

app = typer.Typer(
    name="local",
    help="Track local meetup and networking groups by area.",
    no_args_is_help=True,
)
console = Console()

ROOT_OPT = Annotated[
    Path,
    typer.Option("--root", help="Root db directory."),
]

_FM_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)
_KV_RE = re.compile(r"^(\w[\w_]*):\s*(.*)", re.MULTILINE)


def _parse_frontmatter(text: str) -> dict[str, Any]:
    """Extract simple key-value frontmatter from markdown text."""
    match = _FM_RE.match(text)
    if not match:
        return {}
    block = match.group(1)
    result: dict[str, Any] = {}
    for kv in _KV_RE.finditer(block):
        key, val = kv.group(1), kv.group(2).strip().strip('"')
        result[key] = val
    return result


def _scan_groups(root: Path) -> list[dict[str, Any]]:
    """Walk db/local/ for group.md files and parse their frontmatter."""
    local_dir = root / "local"
    if not local_dir.is_dir():
        return []

    groups: list[dict[str, Any]] = []
    for group_file in sorted(local_dir.rglob("group.md")):
        text = group_file.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        if fm.get("kind") == "local_group":
            fm["_path"] = str(group_file)
            groups.append(fm)
    return groups


@app.command("list")
def local_list(
    root: ROOT_OPT = Path("db"),
    area: Annotated[str, typer.Option("--area", help="Filter by area code.")] = "",
    status: Annotated[str, typer.Option("--status", help="Filter by status.")] = "",
) -> None:
    """List tracked local groups."""
    root = Path(root).expanduser().resolve()
    groups = _scan_groups(root)

    if area:
        groups = [g for g in groups if g.get("area", "").upper() == area.upper()]
    if status:
        groups = [g for g in groups if g.get("status", "") == status]

    if not groups:
        console.print("[dim]No local groups found.[/dim]")
        return

    table = Table(title="Local Groups")
    table.add_column("Area", style="bold")
    table.add_column("Name")
    table.add_column("Platform")
    table.add_column("Cadence")
    table.add_column("Size", justify="right")
    table.add_column("Status")

    for g in groups:
        table.add_row(
            g.get("area", ""),
            g.get("name", g.get("title", "")),
            g.get("platform", ""),
            g.get("cadence", ""),
            g.get("size", ""),
            g.get("status", ""),
        )

    console.print(table)


@app.command("areas")
def local_areas() -> None:
    """Show configured areas and active travel windows."""
    config = load_config()

    if not config.areas:
        console.print(
            "[dim]No areas configured. Create ~/.careeros/career/local.toml[/dim]"
        )
        return

    table = Table(title="Configured Areas")
    table.add_column("Code", style="bold")
    table.add_column("Label")
    table.add_column("Lat")
    table.add_column("Lon")
    table.add_column("Radius (mi)", justify="right")
    table.add_column("Home?")

    for code, ac in sorted(config.areas.items()):
        home = "yes" if code in config.home_areas else ""
        table.add_row(
            ac.code,
            ac.label,
            f"{ac.lat:.4f}",
            f"{ac.lon:.4f}",
            str(ac.radius_mi),
            home,
        )
    console.print(table)

    # Travel windows.
    today = date.today().isoformat()
    active_travel = [tw for tw in config.travel if tw.to_date >= today]
    if active_travel:
        tw_table = Table(title="Travel Windows")
        tw_table.add_column("Area", style="bold")
        tw_table.add_column("From")
        tw_table.add_column("To")
        tw_table.add_column("Reason")
        for tw in active_travel:
            tw_table.add_row(tw.area, tw.from_date, tw.to_date, tw.reason)
        console.print(tw_table)

    # Watch groups.
    if config.watch_groups:
        console.print(
            f"\n[bold]Always-watch groups:[/bold] {', '.join(config.watch_groups)}"
        )


@app.command("upcoming")
def local_upcoming(
    root: ROOT_OPT = Path("db"),
    area: Annotated[str, typer.Option("--area", help="Filter by area code.")] = "",
    days: Annotated[
        int, typer.Option("--days", help="Look-ahead window in days.")
    ] = 60,
) -> None:
    """Fetch upcoming events from tracked groups' iCal feeds."""
    from .events import fetch_group_events

    root = Path(root).expanduser().resolve()
    groups = _scan_groups(root)

    if area:
        groups = [g for g in groups if g.get("area", "").upper() == area.upper()]

    if not groups:
        console.print("[dim]No local groups found.[/dim]")
        return

    all_events = []
    for g in groups:
        platform = g.get("platform", "")
        platform_url = g.get("platform_url", "")

        if not platform_url:
            continue

        from .events import _SUPPORTED_PLATFORMS

        if platform not in _SUPPORTED_PLATFORMS:
            console.print(
                f"[dim]Skipping {g.get('name', '?')} ({platform}) "
                f"-- iCal supported for: {', '.join(sorted(_SUPPORTED_PLATFORMS))}[/dim]"
            )
            continue

        # Derive slug from path.
        path = g.get("_path", "")
        slug = Path(path).parent.name if path else ""
        g["_slug"] = slug

        console.print(f"[dim]Fetching events for {g.get('name', slug)}...[/dim]")
        try:
            events = fetch_group_events(g, days_ahead=days)
            all_events.extend(events)
        except Exception as exc:
            console.print(
                f"[yellow]Warning: failed to fetch {g.get('name', '?')}: {exc}[/yellow]"
            )

    if not all_events:
        console.print("\n[dim]No upcoming events found.[/dim]")
        return

    all_events.sort(key=lambda e: e.start)

    table = Table(title=f"Upcoming Events (next {days} days)")
    table.add_column("Date", style="bold")
    table.add_column("Time")
    table.add_column("Group")
    table.add_column("Event")
    table.add_column("Location")

    for ev in all_events:
        # Parse ISO start for display.
        start_date = ev.start[:10] if len(ev.start) >= 10 else ev.start
        start_time = ev.start[11:16] if len(ev.start) >= 16 else ""
        table.add_row(
            start_date,
            start_time,
            ev.group_name,
            ev.title,
            ev.location[:50] if ev.location else "",
        )

    console.print(table)

    if any(ev.url for ev in all_events):
        console.print("\n[dim]Event URLs:[/dim]")
        for ev in all_events:
            if ev.url:
                console.print(f"  {ev.title}: {ev.url}")


@app.command("seed")
def local_seed(
    urls: Annotated[
        list[str],
        typer.Argument(help="Meetup or Eventbrite group URLs to add."),
    ],
    root: ROOT_OPT = Path("db"),
    area: Annotated[
        str, typer.Option("--area", help="Area code (e.g., SD, LA, CHI).")
    ] = "SD",
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show what would be created without writing."),
    ] = False,
) -> None:
    """Bulk-add groups by scraping public Meetup/Eventbrite pages."""
    from .models import LocalGroup
    from .scraper import scrape_group_url
    from .writer import _slugify, write_group

    root = Path(root).expanduser().resolve()
    written: list[str] = []
    skipped: list[str] = []

    for url in urls:
        console.print(f"[dim]Scraping {url}...[/dim]")
        meta = scrape_group_url(url)

        if not meta.get("slug"):
            console.print(
                f"[yellow]Could not extract slug from {url}, skipping[/yellow]"
            )
            skipped.append(url)
            continue

        slug = _slugify(meta["slug"])
        name = meta.get("name", slug)

        group = LocalGroup(
            slug=slug,
            name=name,
            area=area,
            city=meta.get("city", ""),
            state=meta.get("state", ""),
            platform=meta.get("platform", "meetup"),
            platform_url=meta.get("platform_url", url),
            size=int(meta.get("size", 0)),
            tags=["local", "source:seed"],
        )

        if dry_run:
            console.print(
                f"  [bold]{name}[/bold] ({slug}) — {group.platform}, {group.size} members"
            )
            written.append(name)
            continue

        result = write_group(group, root)
        if result:
            console.print(f"  [green]Created[/green] {result.relative_to(root)}")
            written.append(name)
        else:
            console.print(f"  [dim]Exists, skipped[/dim] {slug}")
            skipped.append(name)

    console.print(f"\n[bold]Seeded:[/bold] {len(written)} groups")
    if skipped:
        console.print(f"[dim]Skipped:[/dim] {len(skipped)}")
    if not dry_run and written:
        console.print(
            "\n[dim]Run `careeros career ingest` to add to search index.[/dim]"
        )


@app.command("add")
def local_add() -> None:
    """Show instructions for adding a new local group."""
    console.print(_ADD_GUIDE)


@app.command("check")
def local_check(root: ROOT_OPT = Path("db")) -> None:
    """Check status of tracked local groups."""
    root = Path(root).expanduser().resolve()
    groups = _scan_groups(root)

    if not groups:
        console.print("[dim]No local groups found.[/dim]")
        return

    # Counts by area.
    area_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    stale: list[str] = []

    for g in groups:
        a = g.get("area", "unknown")
        s = g.get("status", "unknown")
        area_counts[a] = area_counts.get(a, 0) + 1
        status_counts[s] = status_counts.get(s, 0) + 1

        last_checked = g.get("last_checked", "")
        if last_checked and last_checked < _days_ago(90):
            stale.append(g.get("name", g.get("title", "unknown")))

    console.print(f"\n[bold]Total groups:[/bold] {len(groups)}")

    table = Table(title="Groups by Area")
    table.add_column("Area", style="bold")
    table.add_column("Count", justify="right")
    for a, c in sorted(area_counts.items()):
        table.add_row(a, str(c))
    console.print(table)

    table2 = Table(title="Groups by Status")
    table2.add_column("Status", style="bold")
    table2.add_column("Count", justify="right")
    for s, c in sorted(status_counts.items()):
        table2.add_row(s, str(c))
    console.print(table2)

    if stale:
        console.print("\n[yellow]Stale groups (>90 days):[/yellow]")
        for name in stale:
            console.print(f"  - {name}")


def _days_ago(days: int) -> str:
    """Return ISO date string for N days ago."""
    from datetime import timedelta

    return (date.today() - timedelta(days=days)).isoformat()


_ADD_GUIDE = """\
[bold]Adding a Local Group[/bold]

1. Create the directory and file:

   mkdir -p db/local/<AREA>/<group-slug>
   touch db/local/<AREA>/<group-slug>/group.md

2. Add YAML frontmatter:

   ---
   title: "Group Name"
   kind: local_group
   name: "Group Name"
   area: SD
   city: San Diego
   state: CA
   platform: meetup
   platform_url: https://meetup.com/your-group
   website:
   discord:
   slack:
   size: 0
   cadence: monthly
   focus:
     - python
     - machine-learning
   relevance:
     - networking
     - learning
   last_checked: 2026-03-22
   status: active
   tags:
     - local
     - source:manual
   ---
   # Group Name

   ## Links
   - [Meetup](https://meetup.com/your-group)

   ## Focus Areas
   - Python
   - Machine Learning

   ## Notes

3. Ingest into the search index:

   careeros career ingest

4. Verify:

   careeros career local list
   careeros career search "group name"
"""
