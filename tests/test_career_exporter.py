"""End-to-end tests for markdown resume export."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader
from typer.testing import CliRunner

from careeros.career.cli import app
from careeros.career.exporter import default_export_path

runner = CliRunner()


_RESUME_MD = """\
# Test User

**Senior Data Scientist** — San Francisco, CA — test@example.com

## Experience

### Senior Data Scientist · Acme Corp · 2021 – Present

- Drove forecasting accuracy from 70% to 92% on the production demand model.
- Built and operated the model deployment surface used by 8 ML engineers.
- Led the on-call rotation; cut paging volume 60% over two quarters.

### Data Scientist · Globex · 2018 – 2021

- Built the pricing model that became the company's primary KPI dashboard.

## Skills

Python, SQL, FastAPI, Kubernetes, Kafka, Postgres.

## Notes For Final PDF Pass

Keep this to one page if possible.
"""


_COVER_LETTER_MD = """\
Dear Hiring Team,

I'm applying for the Senior Engineer role at Flock Safety because the
problem you're solving — making real-time public-safety decisions reliable
at scale — is exactly the kind of work I'm best at.

Sincerely,
Test User
"""


def _write_resume(tmp_path: Path) -> Path:
    source = tmp_path / "resume.md"
    source.write_text(_RESUME_MD, encoding="utf-8")
    return source


def _write_cover_letter(tmp_path: Path) -> Path:
    source = tmp_path / "cover_letter.md"
    source.write_text(_COVER_LETTER_MD, encoding="utf-8")
    return source


def test_export_generates_html_and_pdf_for_resume(tmp_path: Path) -> None:
    source = _write_resume(tmp_path)
    pdf_out = tmp_path / "resume.pdf"
    html_out = tmp_path / "resume.html"

    result = runner.invoke(
        app,
        [
            "export",
            str(source),
            "--pdf-out",
            str(pdf_out),
            "--html-out",
            str(html_out),
        ],
    )

    assert result.exit_code == 0, result.output
    assert pdf_out.exists()
    assert html_out.exists()

    html = html_out.read_text(encoding="utf-8")
    assert "Test User" in html
    assert "Senior Data Scientist" in html

    reader = PdfReader(str(pdf_out))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Test User" in text
    assert "Acme Corp" in text
    assert "Senior Data Scientist" in text


def test_export_generates_html_and_pdf_for_cover_letter(tmp_path: Path) -> None:
    source = _write_cover_letter(tmp_path)
    pdf_out = tmp_path / "cover_letter.pdf"
    html_out = tmp_path / "cover_letter.html"

    result = runner.invoke(
        app,
        [
            "export",
            str(source),
            "--pdf-out",
            str(pdf_out),
            "--html-out",
            str(html_out),
        ],
    )

    assert result.exit_code == 0, result.output
    assert pdf_out.exists()
    assert html_out.exists()

    html = html_out.read_text(encoding="utf-8")
    assert "Flock Safety" in html
    assert "Dear Hiring Team" in html

    # PDF text extraction can introduce spurious whitespace inside ligatures;
    # assert against a normalized whitespace-stripped version.
    reader = PdfReader(str(pdf_out))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    normalized = "".join(text.split())
    assert "FlockSafety" in normalized
    assert "DearHiringTeam" in normalized


def test_export_defaults_to_dist_pdf_path(tmp_path: Path) -> None:
    source = tmp_path / "subdir" / "resume.md"
    source.parent.mkdir(parents=True)
    source.write_text(_RESUME_MD, encoding="utf-8")

    default_path = default_export_path(source, suffix=".pdf")

    assert default_path.suffix == ".pdf"
    assert default_path.name == "resume.pdf"
