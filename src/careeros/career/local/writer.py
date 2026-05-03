"""Write local group markdown files into the db/ workspace."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import LocalGroup

_SLUG_RE = re.compile(r"[^\w\s-]")
_WS_RE = re.compile(r"[\s_]+")


def _slugify(text: str) -> str:
    slug = _SLUG_RE.sub("", text.lower())
    slug = _WS_RE.sub("-", slug)
    return slug.strip("-")


def _write_file(path: Path, content: str, mode: str) -> Path | None:
    if mode == "skip" and path.exists():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_group(
    group: LocalGroup,
    root: Path,
    *,
    mode: str = "skip",
) -> Path | None:
    """Write a local group as markdown under ``root/local/<area>/<slug>/``.

    Returns the path if written, ``None`` if skipped.
    """
    root = Path(root).expanduser().resolve()
    path = root / "local" / group.area / group.slug / "group.md"
    content = _render_group_markdown(group)
    return _write_file(path, content, mode)


def _render_group_markdown(group: LocalGroup) -> str:
    focus_yaml = "\n".join(f"  - {f}" for f in group.focus) if group.focus else ""
    relevance_yaml = (
        "\n".join(f"  - {r}" for r in group.relevance) if group.relevance else ""
    )
    tags_yaml = "\n".join(f"  - {t}" for t in group.tags) if group.tags else ""

    lines = [
        "---",
        f'title: "{group.name}"',
        "kind: local_group",
        f'name: "{group.name}"',
        f"area: {group.area}",
        f"city: {group.city}",
        f"state: {group.state}",
        f"platform: {group.platform}",
        f"platform_url: {group.platform_url}",
        f"website: {group.website}",
        f"discord: {group.discord}" if group.discord else "discord:",
        f"slack: {group.slack}" if group.slack else "slack:",
        f"size: {group.size}",
        f"cadence: {group.cadence}",
    ]

    if focus_yaml:
        lines.append("focus:")
        lines.append(focus_yaml)
    else:
        lines.append("focus: []")

    if relevance_yaml:
        lines.append("relevance:")
        lines.append(relevance_yaml)
    else:
        lines.append("relevance: []")

    lines.extend(
        [
            f"last_checked: {group.last_checked[:10] if len(group.last_checked) >= 10 else group.last_checked}",
            f"status: {group.status}",
        ]
    )

    if tags_yaml:
        lines.append("tags:")
        lines.append(tags_yaml)
    else:
        lines.append("tags: []")

    lines.extend(
        [
            "---",
            f"# {group.name}",
            "",
        ]
    )

    # Links section.
    links: list[str] = []
    if group.platform_url:
        links.append(f"- [{group.platform.title()}]({group.platform_url})")
    if group.website:
        links.append(f"- [Website]({group.website})")
    if group.discord:
        links.append(f"- [Discord]({group.discord})")
    if group.slack:
        links.append(f"- [Slack]({group.slack})")

    if links:
        lines.append("## Links")
        lines.extend(links)
        lines.append("")

    # Focus section.
    if group.focus:
        lines.append("## Focus Areas")
        for f in group.focus:
            lines.append(f"- {f}")
        lines.append("")

    # Notes placeholder.
    lines.append("## Notes")
    lines.append("")

    return "\n".join(lines)
