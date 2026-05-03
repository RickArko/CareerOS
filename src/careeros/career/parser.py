"""Filesystem parsing and metadata inference for career documents."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import CareerDocument

# Reserved top-level directories under db/ that are NOT owner namespaces.
# Anything else at the top level is treated as a profile-owner workspace
# (e.g. db/jane/, db/jdoe/), with the same section conventions (experience/,
# accomplishments/, stories/, skills/, resumes/).
_RESERVED_TOP_LEVEL = {"jobs", "local", "_templates"}

TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
BINARY_SUFFIXES = {".pdf"}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | BINARY_SUFFIXES
SKIP_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "_templates",
}
HEADER_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


def scan_documents(root: Path) -> list[CareerDocument]:
    """Parse every supported document under the provided db root."""

    root = root.expanduser().resolve()
    documents: list[CareerDocument] = []

    if not root.exists():
        return documents

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.stem.startswith("_template"):
            continue
        documents.append(parse_document(path, root))

    return documents


def parse_document(path: Path, root: Path) -> CareerDocument:
    """Normalize one local document into a structured record."""

    resolved = path.expanduser().resolve()
    root = root.expanduser().resolve()
    rel_to_repo = _relative_to_repo_root(resolved, root)
    source_type = _source_type_from_suffix(resolved.suffix.lower())
    raw_text = ""

    if source_type in {"markdown", "text"}:
        raw_text = resolved.read_text(encoding="utf-8", errors="replace")

    frontmatter, body = _split_frontmatter(raw_text)
    inferred = _infer_from_path(rel_to_repo)

    title = _pick_title(frontmatter, body, resolved.stem)
    kind = _string_value(frontmatter.get("kind")) or inferred["kind"]
    company = _string_value(frontmatter.get("company")) or inferred["company"]
    role = _string_value(frontmatter.get("role")) or inferred["role"]
    status = _string_value(frontmatter.get("status")) or inferred["status"]
    tags = _merge_tags(
        _list_value(frontmatter.get("tags")),
        _list_value(frontmatter.get("skills")),
        inferred["tags"],
    )

    metadata = dict(frontmatter)
    metadata.setdefault("inferred_kind", inferred["kind"])
    metadata.setdefault("inferred_company", inferred["company"])
    metadata.setdefault("inferred_role", inferred["role"])

    body_text = body.strip()
    stat = resolved.stat()
    modified_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    sha256 = _hash_content(resolved, raw_text, source_type)

    return CareerDocument(
        path=str(resolved),
        rel_path=rel_to_repo,
        title=title,
        kind=kind,
        source_type=source_type,
        company=company,
        role=role,
        status=status,
        tags=tags,
        body=body_text,
        metadata=metadata,
        sha256=sha256,
        modified_at=modified_at,
    )


def _source_type_from_suffix(suffix: str) -> str:
    if suffix in {".md", ".markdown"}:
        return "markdown"
    if suffix == ".txt":
        return "text"
    if suffix == ".pdf":
        return "pdf"
    return "file"


def _relative_to_repo_root(path: Path, root: Path) -> str:
    repo_root = root.parent
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.name


def _split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx = -1
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = idx
            break

    if end_idx < 0:
        return {}, text

    metadata = _parse_frontmatter_block(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1 :]).lstrip()
    return metadata, body


def _parse_frontmatter_block(lines: list[str]) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    current_key: str | None = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("- ") and current_key is not None:
            bucket = metadata.setdefault(current_key, [])
            if isinstance(bucket, list):
                bucket.append(_coerce_scalar(stripped[2:].strip()))
            continue

        if ":" not in raw_line:
            continue

        key, value = raw_line.split(":", 1)
        normalized_key = key.strip().lower().replace("-", "_").replace(" ", "_")
        cleaned_value = value.strip()

        if not cleaned_value:
            metadata[normalized_key] = []
            current_key = normalized_key
            continue

        metadata[normalized_key] = _coerce_scalar(cleaned_value)
        current_key = normalized_key

    return metadata


def _coerce_scalar(value: str) -> object:
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    return value


def _infer_from_path(rel_path: str) -> dict[str, object]:
    parts = Path(rel_path).parts
    default: dict[str, object] = {
        "kind": "note",
        "company": "",
        "role": "",
        "status": "",
        "tags": [],
    }

    if not parts:
        return default

    if parts[0] == "db" and len(parts) > 1:
        parts = parts[1:]

    if not parts:
        return default

    if parts[0] not in _RESERVED_TOP_LEVEL:
        # Treat as an owner namespace (db/<owner_slug>/...).  We don't require
        # parts[0] to match config.owner.slug — some workspaces hold materials
        # for multiple owners or imported profiles, and the path conventions
        # are the same regardless.
        if len(parts) < 2:
            default["kind"] = "profile"
            return default
        section = parts[1]
        kind_map = {
            "experience": "experience",
            "accomplishments": "accomplishment",
            "stories": "story",
            "skills": "skill",
            "resumes": "resume",
        }
        default["kind"] = kind_map.get(section, "profile")
        return default

    if parts[0] == "jobs":
        default["company"] = parts[1] if len(parts) > 1 else ""
        default["role"] = parts[2] if len(parts) > 3 else ""
        filename = Path(parts[-1]).stem.lower()
        if any(token in filename for token in ("post", "posting", "description")):
            default["kind"] = "job_posting"
        elif "application" in filename:
            default["kind"] = "application"
        elif "cover" in filename:
            default["kind"] = "cover_letter"
        elif "resume" in filename:
            default["kind"] = "resume"
        else:
            default["kind"] = "job_note"
        return default

    if parts[0] == "local":
        default["kind"] = "local_group"
        if len(parts) > 1:
            default["company"] = parts[1]
        return default

    return default


def _pick_title(frontmatter: dict[str, Any], body: str, stem: str) -> str:
    explicit = _string_value(frontmatter.get("title"))
    if explicit:
        return explicit

    match = HEADER_RE.search(body)
    if match:
        return match.group(1).strip()

    cleaned = stem.replace("-", " ").replace("_", " ").strip()
    return " ".join(part.capitalize() for part in cleaned.split()) or stem


def _string_value(value: object) -> str:
    return str(value).strip() if isinstance(value, str) else ""


def _list_value(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def _merge_tags(*sources: list[str]) -> list[str]:
    seen: set[str] = set()
    tags: list[str] = []
    for source in sources:
        for tag in source:
            normalized = tag.strip().lower()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            tags.append(normalized)
    return tags


def _hash_content(path: Path, raw_text: str, source_type: str) -> str:
    if source_type in {"markdown", "text"}:
        return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    return hashlib.sha256(path.read_bytes()).hexdigest()
