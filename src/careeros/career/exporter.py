"""Markdown to HTML/PDF export helpers for recruiter-facing documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment
from markdown_it import MarkdownIt
from markupsafe import Markup
from weasyprint import HTML

from .parser import parse_document

if TYPE_CHECKING:
    from .models import CareerDocument

_TEMPLATE = """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ document.title }}</title>
    <style>
      @page {
        size: Letter;
        margin: 0.42in 0.5in;
      }

      @page resume-page {
        size: Letter;
        margin: 0.34in 0.42in;
      }

      :root {
        --paper: #ffffff;
        --ink: #17212b;
        --muted: #5d6775;
        --accent: #24384d;
        --accent-soft: #eef3f7;
        --rule: #b8c3ce;
        --rule-strong: #8793a0;
      }

      html {
        background: var(--paper);
      }

      body {
        color: var(--ink);
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        margin: 0;
        text-rendering: optimizeLegibility;
      }

      main.document {
        margin: 0 auto;
        max-width: 100%;
      }

      main.document.resume {
        font-size: 9.25pt;
        line-height: 1.18;
        page: resume-page;
      }

      main.document.cover-letter,
      main.document.letter,
      main.document.note {
        font-family: Georgia, "Times New Roman", serif;
        font-size: 11.2pt;
        line-height: 1.56;
      }

      h1, h2, h3, h4 {
        margin: 0;
      }

      h1 {
        font-size: 22pt;
        font-weight: 700;
        letter-spacing: 0.02em;
        text-align: center;
        line-height: 1.05;
        margin-bottom: 0.04in;
      }

      h1 + p {
        color: var(--muted);
        font-size: 8.85pt;
        letter-spacing: 0.01em;
        text-align: center;
        margin-top: 0;
        margin-bottom: 0.09in;
      }

      h2 {
        border-bottom: 1px solid var(--rule-strong);
        color: var(--accent);
        font-size: 9.35pt;
        font-weight: 700;
        letter-spacing: 0.11em;
        margin-top: 0.13in;
        margin-bottom: 0.05in;
        padding-bottom: 0.02in;
        text-transform: uppercase;
      }

      h3 {
        color: var(--ink);
        font-size: 9.45pt;
        font-weight: 700;
        line-height: 1.22;
        margin-top: 0.085in;
        margin-bottom: 0.03in;
        break-after: avoid;
      }

      p {
        margin: 0 0 0.07in 0;
      }

      ul {
        margin: 0.015in 0 0.07in 0.16in;
        padding: 0;
      }

      li {
        margin: 0 0 0.024in 0;
      }

      strong {
        font-weight: 700;
      }

      code {
        font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
        font-size: 0.9em;
      }

      a {
        color: inherit;
        text-decoration: none;
      }

      hr {
        border: 0;
        border-top: 1px solid var(--rule);
        margin: 0.15in 0;
      }

      main.document.resume h1 + p + h2 {
        border-bottom: 0;
        color: var(--accent);
        font-size: 9.65pt;
        letter-spacing: 0.12em;
        margin-top: 0;
        margin-bottom: 0.035in;
        padding-bottom: 0;
        text-align: center;
      }

      main.document.resume h1 + p + h2 + p {
        color: #273342;
        font-size: 9.05pt;
        line-height: 1.24;
        margin-bottom: 0.09in;
        text-align: left;
      }

      main.document.resume h2 + ul,
      main.document.resume h2 + p {
        margin-top: 0.008in;
      }

      main.document.resume h3 + ul,
      main.document.resume h3 + p {
        break-before: avoid;
      }

      main.document.resume h2:nth-of-type(2) + ul {
        column-count: 2;
        column-gap: 0.18in;
        margin-bottom: 0.05in;
      }

      main.document.resume h2:nth-of-type(2) + ul li {
        break-inside: avoid;
      }

      main.document.resume ul {
        list-style-position: outside;
      }

      main.document.resume li::marker {
        color: var(--accent);
      }

      main.document.resume p,
      main.document.resume li {
        orphans: 2;
        widows: 2;
      }

      main.document.cover-letter p:first-of-type,
      main.document.letter p:first-of-type,
      main.document.note p:first-of-type {
        color: var(--muted);
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        font-size: 9.9pt;
        line-height: 1.35;
        letter-spacing: 0.01em;
        margin-bottom: 0.18in;
      }

      main.document.cover-letter p:nth-of-type(2),
      main.document.letter p:nth-of-type(2),
      main.document.note p:nth-of-type(2) {
        color: #2f3944;
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        font-size: 10pt;
        line-height: 1.35;
        margin-bottom: 0.18in;
      }

      main.document.cover-letter p:nth-of-type(3),
      main.document.letter p:nth-of-type(3),
      main.document.note p:nth-of-type(3) {
        margin-bottom: 0.16in;
      }

      main.document.cover-letter p:last-of-type,
      main.document.letter p:last-of-type,
      main.document.note p:last-of-type {
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        font-size: 10.1pt;
        letter-spacing: 0.02em;
        margin-top: 0.2in;
      }
    </style>
  </head>
  <body>
    <main class="document {{ css_kind }}">
      {{ content }}
    </main>
  </body>
</html>
"""


@dataclass(frozen=True)
class ExportResult:
    """Paths written by a document export."""

    source: Path
    html_path: Path | None = None
    pdf_path: Path | None = None


def export_markdown_document(
    source: Path,
    *,
    html_out: Path | None = None,
    pdf_out: Path | None = None,
) -> ExportResult:
    """Render a markdown document to HTML and/or PDF."""

    resolved = source.expanduser().resolve()
    if resolved.suffix.lower() not in {".md", ".markdown"}:
        raise ValueError("only markdown sources are supported")

    document = load_document(resolved)
    html = render_document_html(document)

    written_html: Path | None = None
    written_pdf: Path | None = None

    if html_out is not None:
        written_html = html_out.expanduser().resolve()
        written_html.parent.mkdir(parents=True, exist_ok=True)
        written_html.write_text(html, encoding="utf-8")

    if pdf_out is not None:
        written_pdf = pdf_out.expanduser().resolve()
        written_pdf.parent.mkdir(parents=True, exist_ok=True)
        HTML(string=html, base_url=str(resolved.parent)).write_pdf(written_pdf)

    return ExportResult(source=resolved, html_path=written_html, pdf_path=written_pdf)


def render_document_html(document: CareerDocument) -> str:
    """Convert a parsed document into standalone styled HTML."""

    markdown = MarkdownIt("commonmark")
    rendered_body = markdown.render(_prepare_markdown_body(document.body))
    css_kind = document.kind.replace("_", "-") if document.kind else "note"

    environment = Environment(autoescape=True)
    template = environment.from_string(_TEMPLATE)
    return template.render(
        document=document,
        css_kind=css_kind,
        content=Markup(rendered_body),
    )


def load_document(source: Path) -> CareerDocument:
    """Parse a markdown document using the local db root when available."""

    root = _discover_root(source)
    return parse_document(source, root)


def default_export_path(source: Path, *, suffix: str) -> Path:
    """Place build artifacts under `dist/`, preserving source-relative structure."""

    resolved = source.expanduser().resolve()
    repo_root = _discover_repo_root(resolved)
    rel_path = resolved.relative_to(repo_root).with_suffix(suffix)
    return repo_root / "dist" / rel_path


def _discover_root(source: Path) -> Path:
    for parent in source.parents:
        if parent.name == "db":
            return parent
    return source.parent


def _discover_repo_root(source: Path) -> Path:
    for parent in source.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return source.parent


_ATX_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_INTERNAL_EXPORT_HEADINGS = {
    "notes for final pdf pass",
    "drafting notes",
    "internal notes",
}


def _prepare_markdown_body(body: str) -> str:
    """Remove internal drafting sections before exporting recruiter-facing docs."""

    lines = body.splitlines()
    kept_lines: list[str] = []
    skip_level: int | None = None

    for line in lines:
        heading = _ATX_HEADING_RE.match(line)

        if skip_level is not None:
            if heading is None:
                continue
            level = len(heading.group(1))
            if level > skip_level:
                continue
            skip_level = None

        if heading is None:
            kept_lines.append(line)
            continue

        level = len(heading.group(1))
        title = _normalize_heading(heading.group(2))
        if title in _INTERNAL_EXPORT_HEADINGS:
            skip_level = level
            continue

        kept_lines.append(line)

    return "\n".join(kept_lines).strip() + "\n"


def _normalize_heading(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()
