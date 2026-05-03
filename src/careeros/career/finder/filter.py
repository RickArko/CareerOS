"""Relevance scoring and filtering for discovered jobs."""

from __future__ import annotations

from ..briefing import _top_keywords
from .models import DiscoveredJob, ProfileQuery, ScoredJob

# Weighting for different match types.
TITLE_WEIGHT = 3.0
SKILL_WEIGHT = 1.5
TERM_WEIGHT = 1.0


def _tokenize_skills(skills: list[str]) -> set[str]:
    """Break multi-word skills into individual lowercase tokens for matching."""
    tokens: set[str] = set()
    for skill in skills:
        for token in _top_keywords(skill, limit=5):
            tokens.add(token)
    return tokens


def score_job(job: DiscoveredJob, query: ProfileQuery) -> ScoredJob:
    """Score a single discovered job against the user's profile query."""
    job_text = f"{job.title} {job.description}"
    job_keywords = set(_top_keywords(job_text, limit=40))
    job_title_keywords = set(_top_keywords(job.title, limit=10))

    profile_terms = {t.lower() for t in query.terms}
    profile_skills = _tokenize_skills(query.skills)
    profile_titles = set(_top_keywords(" ".join(query.titles), limit=20))

    raw_score = 0.0
    matched: list[str] = []

    # Title matches (job title keywords that appear in profile titles).
    title_overlap = job_title_keywords & profile_titles
    raw_score += len(title_overlap) * TITLE_WEIGHT
    matched.extend(sorted(title_overlap))

    # Skill matches (job keywords that appear in profile skills).
    skill_overlap = (job_keywords & profile_skills) - title_overlap
    raw_score += len(skill_overlap) * SKILL_WEIGHT
    matched.extend(sorted(skill_overlap))

    # General term matches.
    term_overlap = (job_keywords & profile_terms) - title_overlap - skill_overlap
    raw_score += len(term_overlap) * TERM_WEIGHT
    matched.extend(sorted(term_overlap))

    # Normalise to 0.0-1.0 relative to what the job asked for, not the
    # entire profile.  This keeps scores meaningful even when the profile
    # is very large.
    total_job_keywords = len(job_keywords)
    total_matched = len(title_overlap) + len(skill_overlap) + len(term_overlap)
    relevance = total_matched / total_job_keywords if total_job_keywords else 0.0
    relevance = min(relevance, 1.0)

    # Unmatched profile terms not found in job.
    all_matched = title_overlap | skill_overlap | term_overlap
    unmatched = sorted((profile_terms | profile_skills | profile_titles) - all_matched)

    return ScoredJob(
        job=job,
        relevance_score=round(relevance, 4),
        matched_terms=matched,
        unmatched_terms=unmatched[:15],
    )


def filter_jobs(
    jobs: list[DiscoveredJob],
    query: ProfileQuery,
    *,
    min_relevance: float = 0.3,
) -> list[ScoredJob]:
    """Score and filter a list of discovered jobs, returning those above threshold."""
    scored = [score_job(job, query) for job in jobs]
    relevant = [s for s in scored if s.relevance_score >= min_relevance]
    relevant.sort(key=lambda s: -s.relevance_score)
    return relevant
