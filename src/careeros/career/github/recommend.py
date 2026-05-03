"""GitHub profile recommendation engines.

Four engines analyze a developer's GitHub profile and produce
actionable recommendations for improving visibility, signal strength,
project contributions, and community engagement.  All functions are
**pure computation** -- no I/O or API calls.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from .models import GitHubRecommendation, RecommendationSet

if TYPE_CHECKING:
    from .models import DeveloperAnalysis, GitHubProfile, ProfileAssessment

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_ML_AI_KEYWORDS: set[str] = {
    "machine learning",
    "deep learning",
    "ml",
    "ai",
    "artificial intelligence",
    "nlp",
    "natural language processing",
    "computer vision",
    "data science",
    "data engineering",
    "pytorch",
    "tensorflow",
    "transformers",
    "llm",
    "large language model",
    "neural network",
    "reinforcement learning",
    "mlops",
    "feature engineering",
    "model training",
}

_ML_REPO_TOPICS: set[str] = {
    "machine-learning",
    "deep-learning",
    "ml",
    "ai",
    "artificial-intelligence",
    "nlp",
    "computer-vision",
    "data-science",
    "pytorch",
    "tensorflow",
    "transformers",
    "llm",
    "mlops",
    "data-engineering",
    "neural-network",
}

# Well-known ML/AI ecosystem projects for project recommendations
_ML_ECOSYSTEM_PROJECTS: list[dict[str, str]] = [
    {
        "name": "PyTorch",
        "url": "https://github.com/pytorch/pytorch",
        "description": (
            "Leading deep learning framework with strong industry adoption"
        ),
        "tags": "pytorch,deep-learning,ml",
    },
    {
        "name": "Hugging Face Transformers",
        "url": "https://github.com/huggingface/transformers",
        "description": (
            "State-of-the-art NLP and ML model hub with thousands of pretrained models"
        ),
        "tags": "transformers,nlp,llm,huggingface",
    },
    {
        "name": "LangChain",
        "url": "https://github.com/langchain-ai/langchain",
        "description": (
            "Framework for building applications with large language models"
        ),
        "tags": "langchain,llm,ai,agents",
    },
    {
        "name": "scikit-learn",
        "url": "https://github.com/scikit-learn/scikit-learn",
        "description": (
            "Classic ML library for classification, regression, and clustering"
        ),
        "tags": "scikit-learn,ml,data-science",
    },
    {
        "name": "FastAPI",
        "url": "https://github.com/fastapi/fastapi",
        "description": ("Modern Python web framework ideal for ML model serving"),
        "tags": "fastapi,api,python,serving",
    },
    {
        "name": "MLflow",
        "url": "https://github.com/mlflow/mlflow",
        "description": (
            "ML lifecycle management: experiment tracking, model registry, deployment"
        ),
        "tags": "mlflow,mlops,experiment-tracking",
    },
    {
        "name": "DVC",
        "url": "https://github.com/iterative/dvc",
        "description": (
            "Data Version Control for ML projects -- tracks data, models, "
            "and experiments"
        ),
        "tags": "dvc,mlops,data-versioning",
    },
    {
        "name": "vLLM",
        "url": "https://github.com/vllm-project/vllm",
        "description": ("High-throughput LLM serving engine with PagedAttention"),
        "tags": "vllm,llm,serving,inference",
    },
    {
        "name": "Gradio",
        "url": "https://github.com/gradio-app/gradio",
        "description": ("Build and share ML demos with a friendly Python interface"),
        "tags": "gradio,ml,demo,ui",
    },
    {
        "name": "Polars",
        "url": "https://github.com/pola-rs/polars",
        "description": ("Blazingly fast DataFrame library for data engineering"),
        "tags": "polars,data-engineering,dataframe",
    },
]

# Curated community resources with San Diego / SoCal focus
_COMMUNITY_RESOURCES: list[dict[str, str]] = [
    {
        "name": "San Diego Python User Group",
        "url": "https://www.meetup.com/pythonsd/",
        "description": (
            "Monthly meetups for Python developers in San Diego. "
            "Great for networking with local ML/AI practitioners."
        ),
        "type": "meetup",
    },
    {
        "name": "San Diego Machine Learning Meetup",
        "url": "https://www.meetup.com/san-diego-machine-learning/",
        "description": (
            "San Diego's ML community with talks on practical ML, "
            "deep learning, and data science."
        ),
        "type": "meetup",
    },
    {
        "name": "SoCal AI & ML Community",
        "url": "https://www.meetup.com/socal-ai-ml/",
        "description": (
            "Southern California group covering AI/ML topics from "
            "research to production deployment."
        ),
        "type": "meetup",
    },
    {
        "name": "SD Data Science",
        "url": "https://www.meetup.com/san-diego-data-science/",
        "description": (
            "San Diego Data Science community connecting data "
            "scientists and ML engineers."
        ),
        "type": "meetup",
    },
    {
        "name": "Hugging Face Discord",
        "url": "https://hf.co/join/discord",
        "description": (
            "Official Hugging Face community for NLP/ML discussions, "
            "model sharing, and collaboration."
        ),
        "type": "online",
    },
    {
        "name": "PyTorch Forums",
        "url": "https://discuss.pytorch.org/",
        "description": (
            "Official PyTorch discussion forum for deep learning "
            "practitioners and contributors."
        ),
        "type": "online",
    },
    {
        "name": "MLOps Community",
        "url": "https://mlops.community/",
        "description": (
            "Community for ML infrastructure and operations engineers. "
            "Slack, meetups, and conferences."
        ),
        "type": "online",
    },
    {
        "name": "Papers with Code",
        "url": "https://github.com/paperswithcode",
        "description": (
            "GitHub org tracking ML papers with open-source "
            "implementations. Great for contributions."
        ),
        "type": "github_org",
    },
]


# ---------------------------------------------------------------------------
# Signal Recommender
# ---------------------------------------------------------------------------


def recommend_signals(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
    analysis: DeveloperAnalysis,
) -> list[GitHubRecommendation]:
    """Recommend improvements to profile signal strength.

    Covers repo metadata, bio keywords, commit patterns, licensing,
    and enterprise readiness signals like Model Cards and SBOMs.
    """
    recs: list[GitHubRecommendation] = []

    # --- Repos missing topics ---
    for repo in profile.repos:
        if repo.is_fork or repo.visibility != "public":
            continue
        if not repo.topics:
            recs.append(
                GitHubRecommendation(
                    category="signal",
                    priority="medium",
                    action="add",
                    title=f"Add topics to {repo.name}",
                    description=(
                        f"Repository '{repo.name}' has no topics. "
                        "Adding relevant topics (e.g., python, "
                        "machine-learning, data-engineering) improves "
                        "discoverability in GitHub search and signals "
                        "domain expertise."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

    # --- Repos missing descriptions ---
    for repo in profile.repos:
        if repo.is_fork or repo.visibility != "public":
            continue
        if not repo.description:
            recs.append(
                GitHubRecommendation(
                    category="signal",
                    priority="medium",
                    action="add",
                    title=f"Add description to {repo.name}",
                    description=(
                        f"Repository '{repo.name}' has no description. "
                        "A concise description helps visitors quickly "
                        "understand the project's purpose and your "
                        "technical focus."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

    # --- Repos missing LICENSE files ---
    for repo in profile.repos:
        if repo.is_fork or repo.visibility != "public":
            continue
        if not repo.license:
            recs.append(
                GitHubRecommendation(
                    category="signal",
                    priority="high",
                    action="add",
                    title=f"Add LICENSE to {repo.name}",
                    description=(
                        f"Repository '{repo.name}' has no license. "
                        "Enterprise recruiters and OSS contributors "
                        "look for clear licensing. Apache-2.0 or MIT "
                        "are standard choices for ML/AI projects."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

    # --- Model Cards for ML-tagged repos ---
    for repo in profile.repos:
        if repo.is_fork or repo.visibility != "public":
            continue
        is_ml_repo = any(t.lower() in _ML_REPO_TOPICS for t in repo.topics) or any(
            kw in (repo.description or "").lower() for kw in _ML_AI_KEYWORDS
        )
        if is_ml_repo:
            recs.append(
                GitHubRecommendation(
                    category="signal",
                    priority="medium",
                    action="add",
                    title=f"Add Model Card to {repo.name}",
                    description=(
                        f"Repository '{repo.name}' appears ML-related "
                        "but may lack a Model Card (MODEL_CARD.md). "
                        "Model Cards document model performance, "
                        "intended use, and limitations -- a strong "
                        "enterprise readiness signal."
                    ),
                    url=repo.url,
                    effort="moderate",
                )
            )

    # --- SPDX SBOM for enterprise signal ---
    public_repos = [
        r for r in profile.repos if not r.is_fork and r.visibility == "public"
    ]
    if public_repos and not any(
        "sbom" in t.lower() for r in public_repos for t in r.topics
    ):
        recs.append(
            GitHubRecommendation(
                category="signal",
                priority="low",
                action="add",
                title="Add SPDX SBOM to key repositories",
                description=(
                    "Software Bill of Materials (SBOM) in SPDX format "
                    "demonstrates enterprise-grade supply chain "
                    "awareness. Consider adding to your most prominent "
                    "repositories."
                ),
                url="",
                effort="moderate",
            )
        )

    # --- ML/AI keywords in bio ---
    bio_lower = (profile.bio or "").lower()
    ml_hits = [kw for kw in _ML_AI_KEYWORDS if kw in bio_lower]
    if len(ml_hits) < 2:
        recs.append(
            GitHubRecommendation(
                category="signal",
                priority="high",
                action="update",
                title="Add ML/AI keywords to your GitHub bio",
                description=(
                    "Your bio has few ML/AI keywords. Adding terms like "
                    "'Machine Learning', 'Deep Learning', 'MLOps', or "
                    "'NLP' helps recruiters and collaborators discover "
                    "your profile through search."
                ),
                url="",
                effort="minimal",
            )
        )

    # --- Commit frequency ---
    if analysis.total_commits < 100:
        recs.append(
            GitHubRecommendation(
                category="signal",
                priority="medium",
                action="update",
                title="Increase commit frequency",
                description=(
                    f"You have {analysis.total_commits} total commits. "
                    "Regular weekly commits demonstrate sustained "
                    "engineering output. Aim for consistent contribution "
                    "patterns visible on your profile."
                ),
                url="",
                effort="significant",
            )
        )

    # --- Issue engagement ---
    issue_count = sum(1 for c in profile.contributions if c.type == "issue")
    if issue_count < 3:
        recs.append(
            GitHubRecommendation(
                category="signal",
                priority="low",
                action="contribute",
                title="Engage with issues on ML/AI projects",
                description=(
                    "Opening or commenting on issues shows thoughtful "
                    "community participation. File well-crafted bug "
                    "reports or feature requests on projects you use."
                ),
                url="",
                effort="minimal",
            )
        )

    return recs


# ---------------------------------------------------------------------------
# Visibility Recommender
# ---------------------------------------------------------------------------


def recommend_visibility(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis,
) -> list[GitHubRecommendation]:
    """Recommend repos to make public, private, or archive.

    Criteria: relevance to ML/AI, code quality signals (description,
    topics, license, stars, recency), and brand coherence.
    """
    recs: list[GitHubRecommendation] = []

    for repo in profile.repos:
        if repo.is_fork:
            continue

        is_ml_relevant = _is_ml_relevant(repo)
        is_recent = _is_recent(repo)
        has_quality = bool(repo.description and repo.topics)

        # --- Suggest making repos public if they show ML competence ---
        if repo.visibility != "public" and is_ml_relevant:
            recs.append(
                GitHubRecommendation(
                    category="visibility",
                    priority="high",
                    action="update",
                    title=f"Make {repo.name} public",
                    description=(
                        f"Repository '{repo.name}' demonstrates ML/AI "
                        "competence but is not public. Making it visible "
                        "strengthens your profile for recruiters and "
                        "collaborators evaluating your skills."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

        # --- Suggest making repos private if they are low quality ---
        if (
            repo.visibility == "public"
            and not is_ml_relevant
            and not is_recent
            and not has_quality
            and repo.stars == 0
        ):
            recs.append(
                GitHubRecommendation(
                    category="visibility",
                    priority="low",
                    action="remove",
                    title=f"Consider making {repo.name} private",
                    description=(
                        f"Repository '{repo.name}' has no description, "
                        "topics, stars, or recent activity. It may "
                        "dilute your profile. Consider making it "
                        "private or archiving it to keep your public "
                        "repos focused on your strengths."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

        # --- Suggest archiving inactive repos ---
        if (
            repo.visibility == "public"
            and not is_recent
            and not repo.stars
            and not is_ml_relevant
        ):
            recs.append(
                GitHubRecommendation(
                    category="visibility",
                    priority="low",
                    action="update",
                    title=f"Archive inactive repo {repo.name}",
                    description=(
                        f"Repository '{repo.name}' has no recent "
                        "activity and no stars. Archiving it signals "
                        "that you curate your public portfolio, a "
                        "positive signal for enterprise evaluators."
                    ),
                    url=repo.url,
                    effort="minimal",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Project Recommender
# ---------------------------------------------------------------------------


def recommend_projects(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis,
) -> list[GitHubRecommendation]:
    """Recommend ML/AI ecosystem projects to use or contribute to.

    Suggestions are based on the developer's tech stack, languages,
    and skills. URLs point to well-known GitHub repositories only.
    """
    recs: list[GitHubRecommendation] = []

    # Build a set of tech the user already uses (from repos, skills)
    user_tech = _collect_user_tech(profile, analysis)

    # Repos the user already has (by name, lowered)
    user_repo_names = {r.name.lower() for r in profile.repos}
    user_starred = {s.lower() for s in profile.starred_repos}

    for project in _ML_ECOSYSTEM_PROJECTS:
        project_tags = set(project["tags"].split(","))
        project_name_lower = project["name"].lower()

        # Skip if user already has this repo or starred it
        if project_name_lower in user_repo_names:
            continue
        already_starred = any(project_name_lower in s for s in user_starred)

        # Check alignment with user's tech
        overlap = project_tags & user_tech
        if not overlap:
            continue

        if already_starred:
            # They know about it -- suggest contributing
            recs.append(
                GitHubRecommendation(
                    category="project",
                    priority="medium",
                    action="contribute",
                    title=f"Contribute to {project['name']}",
                    description=(
                        f"You've starred {project['name']} and your "
                        f"stack overlaps on: {', '.join(sorted(overlap))}. "
                        "Contributing PRs or issues to this project "
                        "signals real-world engagement with the ML/AI "
                        "ecosystem."
                    ),
                    url=project["url"],
                    effort="significant",
                )
            )
        else:
            # Suggest exploring it
            recs.append(
                GitHubRecommendation(
                    category="project",
                    priority="low",
                    action="contribute",
                    title=f"Explore {project['name']}",
                    description=(
                        f"{project['description']}. Your stack overlaps "
                        f"on: {', '.join(sorted(overlap))}. Starring, "
                        "using, or contributing to this project "
                        "strengthens your ML/AI profile."
                    ),
                    url=project["url"],
                    effort="moderate",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Community Recommender
# ---------------------------------------------------------------------------


def recommend_communities(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis,
) -> list[GitHubRecommendation]:
    """Recommend communities with a San Diego / SoCal focus.

    Includes local meetups, online ML/AI communities, and GitHub
    organizations aligned with the developer's interests.
    """
    recs: list[GitHubRecommendation] = []

    location_lower = (profile.location or "").lower()
    is_sd_area = any(
        token in location_lower
        for token in ("san diego", "sd", "socal", "southern california")
    )

    for community in _COMMUNITY_RESOURCES:
        ctype = community["type"]

        # Local meetups: recommend if user is in SD area or location
        # is unknown (they might be local)
        if ctype == "meetup":
            if is_sd_area or not profile.location:
                priority = "high" if is_sd_area else "low"
                recs.append(
                    GitHubRecommendation(
                        category="community",
                        priority=priority,
                        action="join",
                        title=f"Join {community['name']}",
                        description=community["description"],
                        url=community["url"],
                        effort="minimal",
                    )
                )
        elif ctype in ("online", "github_org"):
            # Online communities are relevant regardless of location
            recs.append(
                GitHubRecommendation(
                    category="community",
                    priority="medium",
                    action="join",
                    title=f"Join {community['name']}",
                    description=community["description"],
                    url=community["url"],
                    effort="minimal",
                )
            )

    return recs


# ---------------------------------------------------------------------------
# Aggregator
# ---------------------------------------------------------------------------


def build_recommendations(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
    analysis: DeveloperAnalysis,
) -> RecommendationSet:
    """Run all engines and aggregate into a RecommendationSet."""
    signal_recs = recommend_signals(profile, assessment, analysis)
    visibility_recs = recommend_visibility(profile, analysis)
    project_recs = recommend_projects(profile, analysis)
    community_recs = recommend_communities(profile, analysis)

    categories: dict[str, list[GitHubRecommendation]] = {}
    if signal_recs:
        categories["signal"] = signal_recs
    if visibility_recs:
        categories["visibility"] = visibility_recs
    if project_recs:
        categories["project"] = project_recs
    if community_recs:
        categories["community"] = community_recs

    return RecommendationSet(
        categories=categories,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Markdown renderer
# ---------------------------------------------------------------------------

_CATEGORY_HEADINGS: dict[str, str] = {
    "signal": "Signal Enhancement",
    "visibility": "Visibility",
    "project": "Projects to Explore",
    "community": "Communities",
}


def render_recommendations_markdown(rec_set: RecommendationSet) -> str:
    """Render recommendations as a markdown document with frontmatter."""
    lines: list[str] = [
        "---",
        'title: "GitHub Profile Recommendations"',
        "kind: job_note",
        "source: github",
        "tags: [github, recommendations, profile-optimization]",
        f'generated_at: "{rec_set.generated_at}"',
        "---",
        "",
        "# GitHub Profile Recommendations",
    ]

    for category in ("signal", "visibility", "project", "community"):
        recs = rec_set.categories.get(category, [])
        if not recs:
            continue
        heading = _CATEGORY_HEADINGS.get(category, category.title())
        lines.append("")
        lines.append(f"## {heading}")
        lines.append("")
        for rec in recs:
            priority_tag = rec.priority.upper()
            lines.append(f"- **[{priority_tag}]** {rec.title}")
            lines.append(f"  {rec.description}")
            if rec.url:
                lines.append(f"  Link: {rec.url}")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_ml_relevant(repo: object) -> bool:
    """Check if a repo is ML/AI-relevant based on topics and description."""
    from .models import GitHubRepo

    if not isinstance(repo, GitHubRepo):
        return False
    if any(t.lower() in _ML_REPO_TOPICS for t in repo.topics):
        return True
    desc_lower = (repo.description or "").lower()
    name_lower = repo.name.lower()
    combined = f"{name_lower} {desc_lower}"
    return any(kw in combined for kw in _ML_AI_KEYWORDS)


def _is_recent(repo: object, cutoff_year: str = "2025") -> bool:
    """Check if a repo has been pushed to recently."""
    from .models import GitHubRepo

    if not isinstance(repo, GitHubRepo):
        return False
    return bool(repo.pushed_at and repo.pushed_at[:4] >= cutoff_year)


def _collect_user_tech(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis,
) -> set[str]:
    """Build a set of technologies the user works with."""
    tech: set[str] = set()

    # Languages from repos
    for repo in profile.repos:
        if repo.language:
            tech.add(repo.language.lower())
        for lang in repo.languages:
            tech.add(lang.lower())

    # Topics from repos
    for repo in profile.repos:
        for topic in repo.topics:
            tech.add(topic.lower())

    # Skills from analysis
    for skill in analysis.skills_extracted:
        tech.add(skill.lower())

    # Primary languages from analysis
    for lang in analysis.primary_languages:
        tech.add(lang.lower())

    return tech
