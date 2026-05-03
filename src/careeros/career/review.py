"""Review and rebuild workflow for job application documents.

Provides DOCX export/import for human-friendly editing and a rebuild
pipeline that regenerates all derived files (HTML, PDF, site) from
the edited markdown sources.
"""

from __future__ import annotations

import base64
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from .exporter import export_markdown_document
from .parser import parse_document

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument
    from docx.text.paragraph import Paragraph

# ── Patterns ────────────────────────────────────────────────────────

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)
_ATX_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_BULLET_RE = re.compile(r"^(\s*)[-*]\s+(.*)")
_FRONTMATTER_MARKER = "CAREEROS_FRONTMATTER_B64:"


# ── DOCX export ─────────────────────────────────────────────────────


def export_to_docx(md_path: Path, docx_path: Path | None = None) -> Path:
    """Convert a markdown document to DOCX for editing in Word.

    The YAML frontmatter is stored as a hidden marker paragraph so it can
    be round-tripped on import without hitting Word core-property limits.
    Returns the path to the written .docx file.
    """
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError:
        raise ImportError(
            "python-docx is required for DOCX export.  "
            "Install it with: uv pip install python-docx"
        ) from None

    resolved = md_path.expanduser().resolve()
    text = resolved.read_text(encoding="utf-8")

    # Separate frontmatter from body.
    frontmatter = ""
    body = text
    fm_match = _FRONTMATTER_RE.match(text)
    if fm_match:
        frontmatter = fm_match.group(0)
        body = text[fm_match.end() :]

    doc = Document()

    # Set default font.
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Calibri"
    font.size = Pt(11)

    if frontmatter:
        _store_frontmatter_marker(doc, frontmatter)

    # Parse markdown body into Word elements.
    _render_markdown_to_docx(doc, body)

    if docx_path is None:
        docx_path = resolved.with_suffix(".docx")
    docx_path = docx_path.expanduser().resolve()
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))
    return docx_path


def _render_markdown_to_docx(doc: DocxDocument, body: str) -> None:
    """Walk markdown lines and emit Word paragraphs/lists."""
    lines = body.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Blank line → skip.
        if not stripped:
            i += 1
            continue

        # Horizontal rule.
        if stripped in ("---", "***", "___"):
            i += 1
            continue

        # ATX heading.
        heading_match = _ATX_HEADING_RE.match(stripped)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2)
            para = doc.add_heading(level=min(level, 4))
            _add_inline_runs(para, text)
            i += 1
            continue

        # Bullet list item.
        bullet_match = _BULLET_RE.match(line)
        if bullet_match:
            text = bullet_match.group(2)
            para = doc.add_paragraph(style="List Bullet")
            _add_inline_runs(para, text)
            i += 1
            continue

        # Regular paragraph — collect consecutive non-blank, non-heading lines.
        para_lines = [stripped]
        i += 1
        while i < len(lines):
            next_line = lines[i].strip()
            if not next_line:
                break
            if _ATX_HEADING_RE.match(next_line):
                break
            if _BULLET_RE.match(lines[i]):
                break
            if next_line in ("---", "***", "___"):
                break
            para_lines.append(next_line)
            i += 1

        para = doc.add_paragraph()
        _add_inline_runs(para, " ".join(para_lines))


def _store_frontmatter_marker(doc: DocxDocument, frontmatter: str) -> None:
    """Persist frontmatter as a hidden first paragraph inside the DOCX."""
    from docx.shared import Pt, RGBColor

    encoded = base64.b64encode(frontmatter.encode("utf-8")).decode("ascii")
    para = doc.add_paragraph()
    run = para.add_run(f"{_FRONTMATTER_MARKER}{encoded}")
    font = run.font
    font.hidden = True
    font.size = Pt(1)
    font.color.rgb = RGBColor(255, 255, 255)


def _add_inline_runs(para: Paragraph, text: str) -> None:
    """Split text on **bold** markers into runs with appropriate formatting."""
    parts = _BOLD_RE.split(text)
    for idx, part in enumerate(parts):
        if not part:
            continue
        run = para.add_run(part)
        if idx % 2 == 1:
            run.bold = True


# ── DOCX import ─────────────────────────────────────────────────────


def import_from_docx(docx_path: Path, md_path: Path | None = None) -> Path:
    """Convert an edited DOCX back to markdown, restoring frontmatter.

    Returns the path to the written .md file.
    """
    try:
        from docx import Document
    except ImportError:
        raise ImportError(
            "python-docx is required for DOCX import.  "
            "Install it with: uv pip install python-docx"
        ) from None

    resolved = docx_path.expanduser().resolve()
    doc = Document(str(resolved))

    # Recover frontmatter from the hidden marker paragraph.
    frontmatter = _extract_frontmatter_marker(doc)

    # Convert paragraphs back to markdown.
    md_lines: list[str] = []
    if frontmatter:
        md_lines.append(frontmatter.rstrip("\n"))
        md_lines.append("")

    for para in doc.paragraphs:
        if _is_frontmatter_marker_paragraph(para.text):
            continue

        style_name = para.style.name or ""

        # Heading styles → ATX headings.
        if style_name.startswith("Heading"):
            level_str = style_name.replace("Heading", "").strip()
            level = int(level_str) if level_str.isdigit() else 1
            prefix = "#" * level
            text = _runs_to_markdown(para.runs)
            md_lines.append(f"{prefix} {text}")
            md_lines.append("")
            continue

        # List Bullet → bullet item.
        if "List" in style_name and "Bullet" in style_name:
            text = _runs_to_markdown(para.runs)
            md_lines.append(f"- {text}")
            continue

        # Regular paragraph.
        text = _runs_to_markdown(para.runs)
        if not text.strip():
            md_lines.append("")
            continue
        md_lines.append(text)
        md_lines.append("")

    if md_path is None:
        md_path = resolved.with_suffix(".md")
    md_path = md_path.expanduser().resolve()
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return md_path


def _runs_to_markdown(runs: list) -> str:
    """Convert Word runs back to markdown inline formatting."""
    parts: list[str] = []
    for run in runs:
        text = run.text
        if not text:
            continue
        if run.bold:
            parts.append(f"**{text}**")
        else:
            parts.append(text)
    return "".join(parts)


def _extract_frontmatter_marker(doc: DocxDocument) -> str:
    """Return decoded frontmatter from the hidden marker paragraph, if present."""
    for para in doc.paragraphs:
        text = para.text.strip()
        if not _is_frontmatter_marker_paragraph(text):
            continue
        encoded = text[len(_FRONTMATTER_MARKER) :]
        try:
            return base64.b64decode(encoded.encode("ascii")).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return ""
    return ""


def _is_frontmatter_marker_paragraph(text: str) -> bool:
    return text.startswith(_FRONTMATTER_MARKER)


# ── Rebuild ─────────────────────────────────────────────────────────


@dataclass
class RebuildResult:
    """Summary of what was rebuilt."""

    job_dir: Path
    exported: list[Path] = field(default_factory=list)
    imported_docx: list[Path] = field(default_factory=list)
    site_path: Path | None = None
    errors: list[str] = field(default_factory=list)


def rebuild_application(
    job_dir: Path,
    *,
    import_docx: bool = True,
    generate_site: bool = True,
    posting_path: Path | None = None,
    resume_pdf_path: Path | None = None,
    db: Path | None = None,
) -> RebuildResult:
    """Rebuild all derived files for a job application directory.

    Pipeline:
    1. If edited .docx files are newer than .md counterparts, import them.
    2. Re-export resume.md → resume.html + resume.pdf
    3. Re-export cover_letter.md → cover_letter.html + cover_letter.pdf
    4. Regenerate site/index.html (if posting.md exists)
    5. Copy resume.pdf → site/resume.pdf

    Parameters
    ----------
    job_dir:
        The job application directory (e.g., db/jobs/Exactera/Lead-Data-Platform-Engineer/).
    import_docx:
        When True, check for .docx files newer than their .md counterparts
        and auto-import them before rebuilding.
    generate_site:
        When True, regenerate site/index.html from the posting.
    posting_path:
        Explicit path to the posting.md.  When None, looks for posting.md
        in the job directory or its parent.
    resume_pdf_path:
        When provided, use this PDF instead of the one generated from resume.md.
    db:
        Path to the SQLite career catalog.
    """
    resolved = job_dir.expanduser().resolve()
    result = RebuildResult(job_dir=resolved)

    # ── Step 1: Auto-import newer DOCX files ─────────────────────
    if import_docx:
        _auto_import_docx(resolved, result)

    # ── Step 2: Export markdown documents ─────────────────────────
    for md_name in ("resume.md", "cover_letter.md"):
        md_file = resolved / md_name
        if not md_file.exists():
            continue

        stem = md_file.stem
        html_out = resolved / f"{stem}.html"
        pdf_out = resolved / f"{stem}.pdf"

        try:
            export_result = export_markdown_document(
                md_file, html_out=html_out, pdf_out=pdf_out
            )
            if export_result.html_path:
                result.exported.append(export_result.html_path)
            if export_result.pdf_path:
                result.exported.append(export_result.pdf_path)
        except Exception as exc:
            result.errors.append(f"Export {md_name}: {exc}")

    # ── Step 3: Regenerate site ───────────────────────────────────
    if generate_site:
        _rebuild_site(resolved, result, posting_path, resume_pdf_path, db)

    return result


def _auto_import_docx(job_dir: Path, result: RebuildResult) -> None:
    """Import .docx files that are newer than their .md counterparts."""
    for docx_file in job_dir.glob("*.docx"):
        md_file = docx_file.with_suffix(".md")
        if not md_file.exists():
            continue
        if docx_file.stat().st_mtime <= md_file.stat().st_mtime:
            continue
        try:
            import_from_docx(docx_file, md_file)
            result.imported_docx.append(docx_file)
        except Exception as exc:
            result.errors.append(f"Import {docx_file.name}: {exc}")


def _rebuild_site(
    job_dir: Path,
    result: RebuildResult,
    posting_path: Path | None,
    resume_pdf_path: Path | None,
    db: Path | None,
) -> None:
    """Regenerate the portfolio site for the job directory."""
    # Resolve posting path.
    if posting_path is None:
        for candidate in (job_dir / "posting.md", job_dir.parent / "posting.md"):
            if candidate.exists():
                posting_path = candidate
                break

    if posting_path is None:
        result.errors.append(
            "No posting.md found — skipping site generation.  "
            "Use --posting to specify explicitly."
        )
        return

    # Resolve resume PDF — prefer freshly exported one.
    if resume_pdf_path is None:
        exported_pdf = job_dir / "resume.pdf"
        if exported_pdf.exists():
            resume_pdf_path = exported_pdf

    # Build from resume markdown directly — this gives the richest content
    # since it parses all experiences, skills, and highlights from the resume
    # rather than relying on the briefing engine's content selection.
    _rebuild_site_from_markdown(job_dir, result, resume_pdf_path)


def _rebuild_site_from_markdown(
    job_dir: Path,
    result: RebuildResult,
    resume_pdf_path: Path | None,
) -> None:
    """Fallback: rebuild site directly from resume.md and cover_letter.md.

    This is used when the briefing engine cannot run (e.g., documents
    not ingested) and creates a site from the job-directory markdown
    files directly.
    """
    resume_md = job_dir / "resume.md"

    if not resume_md.exists():
        result.errors.append("No resume.md — cannot build site.")
        return

    from .site.models import JobSiteData, SiteExperience, SiteSkill
    from .site.renderer import render_job_site

    # Parse resume to extract structured data.
    doc = parse_document(resume_md, job_dir)
    company = str(doc.company or "")
    role = str(doc.role or "")
    summary = ""
    experiences: list[SiteExperience] = []
    skills: list[SiteSkill] = []

    # Walk the markdown body to extract sections.
    body = doc.body
    current_section = ""
    current_experience: dict | None = None
    current_highlights: list[str] = []

    for line in body.splitlines():
        stripped = line.strip()
        heading = _ATX_HEADING_RE.match(stripped)

        if heading:
            level = len(heading.group(1))
            text = heading.group(2)

            # Flush any in-progress experience.
            if current_experience and level <= 3:
                current_experience["highlights"] = current_highlights
                experiences.append(SiteExperience(**current_experience))
                current_experience = None
                current_highlights = []

            if level == 1:
                continue  # Name heading
            elif level == 2:
                current_section = text.lower()
                continue
            elif level == 3:
                # Job title line, e.g. "ShipBob — Senior Data Scientist"
                parts = text.split("—")
                exp_company = parts[0].strip() if len(parts) > 1 else company
                exp_role = parts[1].strip() if len(parts) > 1 else text
                current_experience = {
                    "company": exp_company,
                    "role": exp_role,
                    "start": "",
                    "end": "",
                    "highlights": [],
                }
                continue
            continue

        # Bold paragraph right after H1 = subtitle (role title), skip it.
        if stripped.startswith("**") and stripped.endswith("**") and not summary:
            continue

        # Date line under H3.
        if current_experience and stripped.startswith("**") and "–" in stripped:
            date_text = stripped.strip("*").strip()
            date_parts = date_text.split("|")
            time_range = date_parts[0].strip()
            if "–" in time_range:
                start, end = time_range.split("–", 1)
                current_experience["start"] = start.strip()
                current_experience["end"] = end.strip()
            continue

        # Bullet items.
        bullet = _BULLET_RE.match(line)
        if bullet and current_experience:
            current_highlights.append(bullet.group(2).strip())
            continue

        # Tech stack section — extract skill tags.
        # Lines may contain multiple "**Category:** item, item **Cat2:** item"
        if (
            ("technical stack" in current_section or "skills" in current_section)
            and stripped.startswith("**")
            and ":" in stripped
        ):
            # Split on **Bold:** boundaries to handle multiple categories per line.
            segments = re.split(r"\*\*[^*]+\*\*:?\s*", stripped)
            for seg in segments:
                seg = seg.strip().rstrip("*").strip()
                if not seg:
                    continue
                # Collapse parenthetical sub-items into main item.
                # "Databricks (Unity Catalog, Delta Lake, DABs)" → "Databricks"
                seg = re.sub(r"\s*\([^)]*\)", "", seg)
                for item in seg.split(","):
                    item = item.strip().rstrip("*").strip()
                    if item and not item.startswith("**"):
                        skills.append(SiteSkill(name=item))

        # First real paragraph = summary.
        if not summary and stripped and not stripped.startswith(("**", "-", "*", "#")):
            summary = stripped

    # Flush last experience.
    if current_experience:
        current_experience["highlights"] = current_highlights
        experiences.append(SiteExperience(**current_experience))

    data = JobSiteData(
        company=company,
        role=role,
        summary=summary,
        experiences=experiences[:4],
        skills=skills[:20],
        resume_path=resume_pdf_path,
    )

    site_dir = job_dir / "site"
    index_path = render_job_site(data, site_dir, resume_pdf=resume_pdf_path)
    result.site_path = index_path

    # Also copy resume PDF into site directory.
    if resume_pdf_path and resume_pdf_path.exists():
        dest = site_dir / "resume.pdf"
        if resume_pdf_path.resolve() != dest.resolve():
            shutil.copy2(resume_pdf_path, dest)


# ── Scan helpers ────────────────────────────────────────────────────


def find_editable_docs(job_dir: Path) -> list[Path]:
    """Return markdown documents in the job directory suitable for review."""
    resolved = job_dir.expanduser().resolve()
    editable = []
    for name in ("resume.md", "cover_letter.md"):
        path = resolved / name
        if path.exists():
            editable.append(path)
    return editable
