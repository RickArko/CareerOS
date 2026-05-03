"""Extract a search profile from the user's career documents."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..briefing import PROFILE_KINDS, _top_keywords

if TYPE_CHECKING:
    from ..store import CareerStore

from .models import ProfileQuery


def build_profile_query(
    store: CareerStore,
    *,
    keyword_limit: int = 20,
    title_limit: int = 10,
    extra_terms: list[str] | None = None,
) -> ProfileQuery:
    """Analyse the user's profile documents and return a search query.

    Pulls keywords, role titles, skills, and target companies from the
    career catalog so the finder can score discovered jobs.
    """
    profile_docs = store.list_documents(kinds=sorted(PROFILE_KINDS), limit=500)

    # -- keywords from all profile doc bodies ----------------------------------
    all_text = " ".join(str(doc.get("body", "")) for doc in profile_docs)
    terms = _top_keywords(all_text, limit=keyword_limit)

    if extra_terms:
        for term in extra_terms:
            low = term.strip().lower()
            if low and low not in terms:
                terms.append(low)

    # -- role titles from experience docs --------------------------------------
    titles: list[str] = []
    seen_titles: set[str] = set()
    for doc in profile_docs:
        if doc.get("kind") != "experience":
            continue
        role = str(doc.get("role", "")).strip()
        if role and role.lower() not in seen_titles:
            seen_titles.add(role.lower())
            titles.append(role)
    titles = titles[:title_limit]

    # -- skills from skill-kind docs -------------------------------------------
    skills: list[str] = []
    seen_skills: set[str] = set()
    for doc in profile_docs:
        if doc.get("kind") != "skill":
            continue
        title = str(doc.get("title", "")).strip()
        if title and title.lower() not in seen_skills:
            seen_skills.add(title.lower())
            skills.append(title)

    # -- target companies from existing job_posting docs -----------------------
    job_docs = store.list_documents(kind="job_posting", limit=100)
    companies: list[str] = []
    seen_companies: set[str] = set()
    for doc in job_docs:
        company = str(doc.get("company", "")).strip()
        if company and company.lower() not in seen_companies:
            seen_companies.add(company.lower())
            companies.append(company)

    return ProfileQuery(
        terms=terms,
        titles=titles,
        skills=skills,
        companies=companies,
    )
