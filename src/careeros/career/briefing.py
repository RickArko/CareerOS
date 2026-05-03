"""Relevance scoring and brief generation for job application work."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from .models import BriefMatch, CareerBrief

if TYPE_CHECKING:
    from .store import CareerStore

PROFILE_KINDS = {
    "profile",
    "experience",
    "accomplishment",
    "story",
    "skill",
    "resume",
}
STOP_WORDS = {
    "about",
    "across",
    "after",
    "all",
    "also",
    "and",
    "apply",
    "are",
    "base",
    "because",
    "been",
    "begin",
    "being",
    "believe",
    "benefit",
    "benefits",
    "best",
    "between",
    "both",
    "build",
    "building",
    "business",
    "but",
    "can",
    "career",
    "come",
    "communities",
    "company",
    "could",
    "create",
    "data",
    "days",
    "developing",
    "drive",
    "each",
    "employees",
    "end",
    "ensure",
    "equity",
    "even",
    "every",
    "experience",
    "first",
    "for",
    "from",
    "full",
    "get",
    "good",
    "great",
    "has",
    "have",
    "health",
    "help",
    "how",
    "including",
    "information",
    "into",
    "its",
    "job",
    "just",
    "keep",
    "know",
    "like",
    "long",
    "look",
    "make",
    "many",
    "may",
    "models",
    "more",
    "most",
    "need",
    "new",
    "not",
    "notes",
    "now",
    "offer",
    "one",
    "only",
    "opportunity",
    "other",
    "our",
    "over",
    "own",
    "part",
    "people",
    "please",
    "project",
    "receive",
    "related",
    "role",
    "safety",
    "salary",
    "science",
    "scientist",
    "should",
    "some",
    "start",
    "stipend",
    "strong",
    "such",
    "support",
    "take",
    "tax",
    "team",
    "than",
    "that",
    "the",
    "their",
    "them",
    "they",
    "this",
    "through",
    "time",
    "tools",
    "use",
    "using",
    "very",
    "want",
    "way",
    "weeks",
    "well",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "will",
    "with",
    "work",
    "working",
    "would",
    "year",
    "you",
    "your",
}
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.-]{2,}")
KIND_WEIGHT = {
    "accomplishment": 3.0,
    "experience": 2.5,
    "story": 2.0,
    "skill": 1.5,
    "profile": 1.0,
    "resume": 1.0,
}
TAG_MATCH_BONUS = 2.0


def build_brief(
    store: CareerStore,
    identifier: str | Path,
    *,
    limit: int = 8,
) -> CareerBrief:
    """Build a lightweight matching brief for a job or application document."""

    target = store.get_document(identifier)
    if target is None:
        raise FileNotFoundError(identifier)

    query_terms = _build_query_terms(target)
    target_tags = {
        str(tag).strip().lower() for tag in target.get("tags", []) if str(tag).strip()
    }
    profile_docs = store.list_documents(kinds=sorted(PROFILE_KINDS), limit=500)

    matches: list[BriefMatch] = []
    covered_terms: set[str] = set()

    for doc in profile_docs:
        doc_terms = _build_doc_terms(doc)
        overlap = sorted(query_terms & doc_terms)
        if not overlap:
            continue

        covered_terms.update(overlap)
        doc_tags = {
            str(tag).strip().lower() for tag in doc.get("tags", []) if str(tag).strip()
        }
        tag_overlap = set(overlap) & target_tags & doc_tags
        tag_bonus = len(tag_overlap) * TAG_MATCH_BONUS
        score = (
            len(overlap) + KIND_WEIGHT.get(str(doc.get("kind", "")), 0.0) + tag_bonus
        )
        matches.append(
            BriefMatch(
                path=str(doc["path"]),
                rel_path=str(doc["rel_path"]),
                title=str(doc["title"]),
                kind=str(doc["kind"]),
                company=str(doc.get("company", "")),
                role=str(doc.get("role", "")),
                score=score,
                overlap_terms=overlap[:8],
            )
        )

    matches.sort(key=lambda item: (-item.score, item.kind, item.title))
    top_matches = matches[:limit]

    top_covered_terms: set[str] = set()
    for match in top_matches:
        top_covered_terms.update(match.overlap_terms)

    uncovered = [term for term in query_terms if term not in top_covered_terms][:10]

    return CareerBrief(
        target_path=str(target["path"]),
        target_rel_path=str(target["rel_path"]),
        target_title=str(target["title"]),
        target_kind=str(target["kind"]),
        company=str(target.get("company", "")),
        role=str(target.get("role", "")),
        status=str(target.get("status", "")),
        query_terms=sorted(query_terms),
        supporting_docs=top_matches,
        uncovered_terms=uncovered,
    )


def render_brief_markdown(brief: CareerBrief) -> str:
    """Render a portable markdown brief for local AI workflows."""

    lines = [
        f"# Application Brief: {brief.target_title}",
        "",
        f"- Kind: `{brief.target_kind}`",
        f"- Company: `{brief.company or 'n/a'}`",
        f"- Role: `{brief.role or 'n/a'}`",
        f"- Status: `{brief.status or 'n/a'}`",
        f"- Source: `{brief.target_rel_path}`",
        "",
        "## Focus Terms",
    ]

    if brief.query_terms:
        lines.extend(f"- {term}" for term in brief.query_terms)
    else:
        lines.append("- None extracted")

    lines.extend(["", "## Strongest Supporting Docs"])
    if brief.supporting_docs:
        for match in brief.supporting_docs:
            overlap = ", ".join(match.overlap_terms) or "n/a"
            lines.append(
                f"- `{match.kind}` {match.title} ({match.rel_path}) | overlap: {overlap}"
            )
    else:
        lines.append("- No profile evidence matched yet")

    lines.extend(["", "## Likely Gaps"])
    if brief.uncovered_terms:
        lines.extend(f"- {term}" for term in brief.uncovered_terms)
    else:
        lines.append("- No obvious gaps from the current keyword pass")

    return "\n".join(lines)


def _build_query_terms(target: dict[str, object]) -> set[str]:
    header_pieces = [
        str(target.get("title", "")),
        str(target.get("company", "")),
        str(target.get("role", "")),
    ]
    tags = {
        str(tag).strip().lower() for tag in target.get("tags", []) if str(tag).strip()
    }
    header_keywords = _top_keywords(" ".join(header_pieces), limit=8)
    body_keywords = _top_keywords(str(target.get("body", "")), limit=8)
    return set(header_keywords) | set(body_keywords) | tags


def _build_doc_terms(doc: dict[str, object]) -> set[str]:
    pieces = [
        str(doc.get("title", "")),
        str(doc.get("company", "")),
        str(doc.get("role", "")),
        " ".join(str(tag) for tag in doc.get("tags", [])),
        str(doc.get("body", "")),
    ]
    tags = {str(tag).strip().lower() for tag in doc.get("tags", []) if str(tag).strip()}
    return set(_top_keywords(" ".join(pieces), limit=20)) | tags


def _top_keywords(text: str, *, limit: int) -> list[str]:
    counts = Counter()
    for token in TOKEN_RE.findall(text.lower()):
        if token in STOP_WORDS or token.isdigit():
            continue
        counts[token] += 1
    return [term for term, _ in counts.most_common(limit)]
