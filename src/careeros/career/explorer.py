"""Interactive memory explorer — self-contained HTML for navigating the career DB."""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jinja2 import Environment, FileSystemLoader

if TYPE_CHECKING:
    from .store import CareerStore

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "templates"


# ---------------------------------------------------------------------------
# Relationship extraction
# ---------------------------------------------------------------------------


def _build_edges(
    docs: list[dict[str, Any]],
) -> list[dict[str, str | float]]:
    """Build edges between documents based on shared tags and company."""
    edges: list[dict[str, str | float]] = []
    tag_index: dict[str, list[int]] = defaultdict(list)
    company_index: dict[str, list[int]] = defaultdict(list)

    for i, doc in enumerate(docs):
        for tag in doc.get("tags", []):
            tag_lower = str(tag).strip().lower()
            if tag_lower:
                tag_index[tag_lower].append(i)
        company = str(doc.get("company", "")).strip()
        if company:
            company_index[company.lower()].append(i)

    # Shared tags → edges (cap per pair to avoid explosion)
    seen_pairs: set[tuple[int, int]] = set()
    for _tag, members in tag_index.items():
        if len(members) > 30:
            continue  # skip very common tags
        for a in members:
            for b in members:
                if a >= b:
                    continue
                pair = (a, b)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    edges.append(
                        {
                            "source": docs[a]["rel_path"],
                            "target": docs[b]["rel_path"],
                            "type": "tag",
                            "weight": 0.5,
                        }
                    )

    # Same company → edges
    for _company, members in company_index.items():
        for a in members:
            for b in members:
                if a >= b:
                    continue
                pair = (a, b)
                if pair in seen_pairs:
                    # Strengthen existing edge
                    for e in edges:
                        if (
                            e["source"] == docs[a]["rel_path"]
                            and e["target"] == docs[b]["rel_path"]
                        ):
                            e["weight"] = float(e["weight"]) + 0.5
                            break
                else:
                    seen_pairs.add(pair)
                    edges.append(
                        {
                            "source": docs[a]["rel_path"],
                            "target": docs[b]["rel_path"],
                            "type": "company",
                            "weight": 0.3,
                        }
                    )

    return edges


def _compute_stats(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute summary statistics for the explorer dashboard."""
    kind_counts: Counter[str] = Counter()
    company_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()

    for doc in docs:
        kind_counts[doc.get("kind", "unknown")] += 1
        company = doc.get("company", "")
        if company:
            company_counts[company] += 1
        for tag in doc.get("tags", []):
            tag_str = str(tag).strip().lower()
            if tag_str:
                tag_counts[tag_str] += 1

    return {
        "total_docs": len(docs),
        "kinds": dict(kind_counts.most_common()),
        "companies": dict(company_counts.most_common(30)),
        "top_tags": dict(tag_counts.most_common(50)),
    }


# ---------------------------------------------------------------------------
# Document serialization for JSON embedding
# ---------------------------------------------------------------------------


def _serialize_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize a document dict for JSON embedding (strip large body)."""
    body = str(doc.get("body", ""))
    # Keep a preview for display, full body for search
    preview = body[:500] + "..." if len(body) > 500 else body
    return {
        "rel_path": doc.get("rel_path", ""),
        "title": doc.get("title", ""),
        "kind": doc.get("kind", ""),
        "company": doc.get("company", ""),
        "role": doc.get("role", ""),
        "status": doc.get("status", ""),
        "tags": doc.get("tags", []),
        "preview": preview,
        "body": body,
        "modified_at": doc.get("modified_at", ""),
    }


# ---------------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------------


def generate_explorer(
    store: CareerStore,
    output_path: Path,
) -> Path:
    """Generate an interactive HTML explorer from the career store.

    Parameters
    ----------
    store:
        An open :class:`CareerStore` with ingested documents.
    output_path:
        File path for the output HTML. Parent dirs created automatically.

    Returns
    -------
    Path
        Absolute path to the written HTML file.
    """
    # Load all documents (high limit to get everything)
    docs = store.list_documents(limit=2000)
    if not docs:
        logger.warning("No documents in store — explorer will be empty.")

    serialized = [_serialize_doc(d) for d in docs]
    edges = _build_edges(docs)
    stats = _compute_stats(docs)

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=True,
    )
    template = env.get_template("explorer.html")
    style_css = (_TEMPLATES_DIR / "explorer.css").read_text(encoding="utf-8")

    generated_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    html = template.render(
        documents_json=json.dumps(serialized, ensure_ascii=True),
        edges_json=json.dumps(edges, ensure_ascii=True),
        stats_json=json.dumps(stats, ensure_ascii=True),
        stats=stats,
        style_css=style_css,
        generated_at=generated_at,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path.resolve()
