"""Render JobSiteData to a self-contained HTML file."""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

from careeros.config import load as load_careeros_config

if TYPE_CHECKING:
    from .models import JobSiteData

_TEMPLATES_DIR = Path(__file__).parent / "templates"


def render_job_site(
    data: JobSiteData,
    output_dir: Path,
    resume_pdf: Path | None = None,
) -> Path:
    """Render a tailored job site to *output_dir*/index.html.

    Parameters
    ----------
    data:
        Populated :class:`JobSiteData` with all content for the page.
    output_dir:
        Directory where ``index.html`` (and optionally ``resume.pdf``)
        will be written.  Created if it does not exist.
    resume_pdf:
        Optional path to an existing PDF file.  When provided and the
        file exists it is copied into *output_dir* as ``resume.pdf``
        and the template receives the path so the download link is
        rendered.

    Returns
    -------
    Path
        Absolute path to the written ``index.html``.
    """

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=True,
    )
    template = env.get_template("job_site.html")

    style_css = (_TEMPLATES_DIR / "style.css").read_text(encoding="utf-8")

    # Build the template context from the dataclass fields.
    context: dict[str, object] = dataclasses.asdict(data)

    # The template iterates over dataclass instances (accessing .role,
    # .company, etc.), but asdict() converts nested dataclasses to plain
    # dicts.  Pass the original lists so Jinja attribute access works.
    context["experiences"] = data.experiences
    context["projects"] = data.projects
    context["skills"] = data.skills
    context["metrics"] = data.metrics
    context["alignments"] = data.alignments
    context["stack"] = data.stack
    context["education"] = data.education
    context["primary_tags"] = data.primary_tags
    context["secondary_tags"] = data.secondary_tags
    context["generated_at"] = data.generated_at
    # Inline CSS must not be HTML-escaped (e.g. quotes in font-family lists).
    context["style_css"] = Markup(style_css)

    # Owner identity comes from careeros.config so the template renders the
    # current user's name, links, and contact info.
    context["owner"] = load_careeros_config().owner

    # Determine whether the resume link should appear.  We only set
    # resume_path in the context when a real PDF will be present in the
    # output directory.
    if resume_pdf is not None and resume_pdf.exists():
        context["resume_path"] = "resume.pdf"
    else:
        context["resume_path"] = None

    html = template.render(**context)

    output_dir.mkdir(parents=True, exist_ok=True)
    index_path = output_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")

    if resume_pdf is not None and resume_pdf.exists():
        dest = output_dir / "resume.pdf"
        if resume_pdf.resolve() != dest.resolve():
            shutil.copy2(resume_pdf, dest)

    return index_path
