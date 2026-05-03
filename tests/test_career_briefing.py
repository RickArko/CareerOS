"""Tests for briefing tag-match bonus scoring."""

from __future__ import annotations

from pathlib import Path

from careeros.career.briefing import TAG_MATCH_BONUS, KIND_WEIGHT, build_brief
from careeros.career.models import CareerDocument
from careeros.career.store import CareerStore


def _make_doc(
    tmp_path: Path,
    *,
    name: str,
    kind: str,
    tags: list[str],
    body: str = "",
    company: str = "",
    role: str = "",
) -> CareerDocument:
    """Helper to build a CareerDocument rooted under tmp_path."""
    rel = f"db/{name}.md"
    return CareerDocument(
        path=str(tmp_path / rel),
        rel_path=rel,
        title=name,
        kind=kind,
        source_type="markdown",
        company=company,
        role=role,
        tags=tags,
        body=body,
        sha256="abc123",
        modified_at="2026-01-01T00:00:00+00:00",
    )


def test_tag_match_bonus_increases_score(tmp_path: Path) -> None:
    """Tag overlap between a posting and a profile doc boosts the doc's score."""
    store = CareerStore(path=tmp_path / "career.db")

    posting = _make_doc(
        tmp_path,
        name="posting",
        kind="job_posting",
        tags=["forecasting", "cloud", "python"],
        body="We need forecasting and cloud and python skills.",
        company="Acme",
        role="Engineer",
    )
    skill_doc = _make_doc(
        tmp_path,
        name="cloud-skill",
        kind="skill",
        tags=["cloud", "infrastructure"],
        body="cloud infrastructure automation",
    )
    accomplishment_doc = _make_doc(
        tmp_path,
        name="forecast-accomplishment",
        kind="accomplishment",
        tags=["forecasting"],
        body="Built a python forecasting pipeline.",
    )

    store.upsert_document(posting)
    store.upsert_document(skill_doc)
    store.upsert_document(accomplishment_doc)

    brief = build_brief(store, posting.path)

    supporting_paths = [doc.path for doc in brief.supporting_docs]
    assert skill_doc.path in supporting_paths, "skill doc should appear in supporting_docs"
    assert "cloud" not in brief.uncovered_terms, "cloud should be covered by skill doc"

    store.close()


def test_tag_match_bonus_value(tmp_path: Path) -> None:
    """Score must include the tag bonus on top of overlap count + kind weight."""
    store = CareerStore(path=tmp_path / "career.db")

    posting = _make_doc(
        tmp_path,
        name="deploy-posting",
        kind="job_posting",
        tags=["cloud", "deployment"],
        body="Looking for cloud deployment expertise.",
        company="Beta",
        role="SRE",
    )
    skill_doc = _make_doc(
        tmp_path,
        name="deploy-skill",
        kind="skill",
        tags=["cloud", "deployment"],
        body="infrastructure",
    )

    store.upsert_document(posting)
    store.upsert_document(skill_doc)

    brief = build_brief(store, posting.path)

    assert len(brief.supporting_docs) == 1, "exactly one profile doc expected"
    match = brief.supporting_docs[0]

    overlap_count = len(match.overlap_terms)
    kind_weight = KIND_WEIGHT["skill"]

    # The score must exceed overlap + kind weight because both tags match
    assert match.score > overlap_count + kind_weight, (
        f"tag bonus not applied: score={match.score}, "
        f"overlap={overlap_count}, kind_weight={kind_weight}"
    )

    # Verify the exact formula: overlap_count + kind_weight + tag_matches * TAG_MATCH_BONUS
    tag_matches = len({"cloud", "deployment"} & set(match.overlap_terms))
    expected_score = overlap_count + kind_weight + (tag_matches * TAG_MATCH_BONUS)
    assert match.score == expected_score, (
        f"expected {expected_score}, got {match.score}"
    )

    store.close()
