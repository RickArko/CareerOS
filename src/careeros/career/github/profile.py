"""Profile state analyzer and README generator.

Evaluates a GitHub profile for ML/AI enterprise readiness signals
and generates a profile README.md that positions the developer for
roles at scale.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .models import ProfileAssessment, ProfileSignal

if TYPE_CHECKING:
    from .models import DeveloperAnalysis, GitHubProfile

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

_ML_LANGUAGES: set[str] = {
    "python",
    "jupyter notebook",
    "r",
    "julia",
}

# Badge markdown for tech stack (simple markdown, no external services)
_TECH_BADGES: dict[str, str] = {
    "python": "`Python`",
    "typescript": "`TypeScript`",
    "javascript": "`JavaScript`",
    "rust": "`Rust`",
    "go": "`Go`",
    "java": "`Java`",
    "c++": "`C++`",
    "c#": "`C#`",
    "ruby": "`Ruby`",
    "shell": "`Shell`",
    "sql": "`SQL`",
    "r": "`R`",
    "julia": "`Julia`",
    "jupyter notebook": "`Jupyter`",
    "pytorch": "`PyTorch`",
    "tensorflow": "`TensorFlow`",
    "docker": "`Docker`",
    "kubernetes": "`Kubernetes`",
    "aws": "`AWS`",
    "gcp": "`GCP`",
    "azure": "`Azure`",
    "terraform": "`Terraform`",
    "fastapi": "`FastAPI`",
    "django": "`Django`",
    "react": "`React`",
    "postgresql": "`PostgreSQL`",
    "redis": "`Redis`",
    "sqlite": "`SQLite`",
}

# Weights for score calculation by category
_CATEGORY_WEIGHTS: dict[str, float] = {
    "bio": 0.25,
    "repos": 0.30,
    "activity": 0.20,
    "readme": 0.10,
    "social": 0.15,
}


# ---------------------------------------------------------------------------
# Profile assessment
# ---------------------------------------------------------------------------


def assess_profile(profile: GitHubProfile) -> ProfileAssessment:
    """Evaluate profile signals for ML/AI enterprise readiness."""
    signals: list[ProfileSignal] = []

    signals.extend(_assess_bio(profile))
    signals.extend(_assess_repos(profile))
    signals.extend(_assess_activity(profile))
    signals.extend(_assess_readme(profile))
    signals.extend(_assess_social(profile))

    overall_score = _compute_overall_score(signals)
    top_strengths = _extract_strengths(signals)
    critical_gaps = _extract_gaps(signals)

    return ProfileAssessment(
        username=profile.username,
        signals=signals,
        overall_score=overall_score,
        top_strengths=top_strengths,
        critical_gaps=critical_gaps,
    )


# ---------------------------------------------------------------------------
# Bio signals
# ---------------------------------------------------------------------------


def _assess_bio(profile: GitHubProfile) -> list[ProfileSignal]:
    """Assess bio-related profile fields."""
    signals: list[ProfileSignal] = []

    # Company
    if profile.company:
        signals.append(
            ProfileSignal(
                category="bio",
                name="company",
                status="strong",
                current_value=profile.company,
                recommendation="",
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="bio",
                name="company",
                status="missing",
                current_value="",
                recommendation=(
                    "Add your current company or 'Available for ML/AI roles' "
                    "to signal professional status."
                ),
            )
        )

    # Location
    if profile.location:
        signals.append(
            ProfileSignal(
                category="bio",
                name="location",
                status="strong",
                current_value=profile.location,
                recommendation="",
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="bio",
                name="location",
                status="missing",
                current_value="",
                recommendation=(
                    "Add your location (e.g., San Diego, CA) to help "
                    "recruiters find you for local or hybrid roles."
                ),
            )
        )

    # Blog / website
    if profile.blog:
        signals.append(
            ProfileSignal(
                category="bio",
                name="blog",
                status="strong",
                current_value=profile.blog,
                recommendation="",
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="bio",
                name="blog",
                status="weak",
                current_value="",
                recommendation=(
                    "Add a personal website or blog URL to showcase "
                    "your ML/AI writing and projects."
                ),
            )
        )

    # ML/AI keywords in bio
    bio_lower = profile.bio.lower() if profile.bio else ""
    ml_hits = [kw for kw in _ML_AI_KEYWORDS if kw in bio_lower]
    if ml_hits:
        signals.append(
            ProfileSignal(
                category="bio",
                name="ml_keywords",
                status="strong" if len(ml_hits) >= 2 else "present",
                current_value=", ".join(ml_hits[:5]),
                recommendation=(
                    ""
                    if len(ml_hits) >= 2
                    else (
                        "Add more ML/AI keywords to your bio "
                        "(e.g., machine learning, deep learning, MLOps)."
                    )
                ),
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="bio",
                name="ml_keywords",
                status="missing",
                current_value="",
                recommendation=(
                    "Add ML/AI keywords to your bio to signal domain "
                    "expertise (e.g., 'ML Engineer | NLP | MLOps')."
                ),
            )
        )

    return signals


# ---------------------------------------------------------------------------
# Repos signals
# ---------------------------------------------------------------------------


def _assess_repos(profile: GitHubProfile) -> list[ProfileSignal]:
    """Assess repository-related signals."""
    signals: list[ProfileSignal] = []

    # Pinned repos
    if profile.pinned_repos:
        count = len(profile.pinned_repos)
        signals.append(
            ProfileSignal(
                category="repos",
                name="pinned_repos",
                status="strong" if count >= 4 else "present",
                current_value=f"{count} pinned",
                recommendation=(
                    ""
                    if count >= 4
                    else (
                        "Pin 4-6 repos that showcase ML/AI work, "
                        "system design, or open-source contributions."
                    )
                ),
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="repos",
                name="pinned_repos",
                status="missing",
                current_value="none",
                recommendation=(
                    "Pin 4-6 repositories that demonstrate ML/AI "
                    "expertise and engineering maturity."
                ),
            )
        )

    # ML-relevant repos
    ml_repos = _find_ml_repos(profile)
    if ml_repos:
        signals.append(
            ProfileSignal(
                category="repos",
                name="ml_repos",
                status="strong" if len(ml_repos) >= 3 else "present",
                current_value=f"{len(ml_repos)} ML-relevant repos",
                recommendation=(
                    ""
                    if len(ml_repos) >= 3
                    else "Create more ML/AI-focused repositories to strengthen your profile."
                ),
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="repos",
                name="ml_repos",
                status="missing",
                current_value="0 ML-relevant repos",
                recommendation=(
                    "Create repositories demonstrating ML/AI work: "
                    "model training, data pipelines, or ML tooling."
                ),
            )
        )

    # Stars across repos
    total_stars = sum(r.stars for r in profile.repos)
    if total_stars >= 50:
        status = "strong"
    elif total_stars >= 10:
        status = "present"
    elif total_stars >= 1:
        status = "weak"
    else:
        status = "missing"
    signals.append(
        ProfileSignal(
            category="repos",
            name="stars",
            status=status,
            current_value=f"{total_stars} total stars",
            recommendation=(
                ""
                if total_stars >= 10
                else (
                    "Improve repo READMEs with clear descriptions, "
                    "usage examples, and visuals to attract stars."
                )
            ),
        )
    )

    # Recent repo activity
    recent_repos = [
        r for r in profile.repos if r.pushed_at and r.pushed_at[:4] >= "2025"
    ]
    if recent_repos:
        signals.append(
            ProfileSignal(
                category="repos",
                name="recent_activity",
                status="strong" if len(recent_repos) >= 3 else "present",
                current_value=f"{len(recent_repos)} repos pushed in 2025+",
                recommendation=(
                    ""
                    if len(recent_repos) >= 3
                    else "Push recent commits to show active development."
                ),
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="repos",
                name="recent_activity",
                status="weak",
                current_value="no recent pushes",
                recommendation=(
                    "Push commits to at least 2-3 repos recently "
                    "to show you are actively building."
                ),
            )
        )

    return signals


# ---------------------------------------------------------------------------
# Activity signals
# ---------------------------------------------------------------------------


def _assess_activity(profile: GitHubProfile) -> list[ProfileSignal]:
    """Assess commit and contribution activity."""
    signals: list[ProfileSignal] = []

    # Commit frequency
    commit_count = len(profile.commits)
    if commit_count >= 500:
        status = "strong"
    elif commit_count >= 100:
        status = "present"
    elif commit_count >= 1:
        status = "weak"
    else:
        status = "missing"
    signals.append(
        ProfileSignal(
            category="activity",
            name="commit_frequency",
            status=status,
            current_value=f"{commit_count} commits",
            recommendation=(
                ""
                if commit_count >= 100
                else (
                    "Commit consistently to show sustained engineering output. "
                    "Aim for regular weekly contributions."
                )
            ),
        )
    )

    # PR contributions
    pr_count = sum(1 for c in profile.contributions if c.type == "pull_request")
    if pr_count >= 20:
        status = "strong"
    elif pr_count >= 5:
        status = "present"
    elif pr_count >= 1:
        status = "weak"
    else:
        status = "missing"
    signals.append(
        ProfileSignal(
            category="activity",
            name="pr_contributions",
            status=status,
            current_value=f"{pr_count} pull requests",
            recommendation=(
                ""
                if pr_count >= 5
                else (
                    "Open pull requests on open-source ML/AI projects "
                    "to demonstrate collaboration skills."
                )
            ),
        )
    )

    # Issue engagement
    issue_count = sum(1 for c in profile.contributions if c.type == "issue")
    if issue_count >= 10:
        status = "strong"
    elif issue_count >= 3:
        status = "present"
    elif issue_count >= 1:
        status = "weak"
    else:
        status = "missing"
    signals.append(
        ProfileSignal(
            category="activity",
            name="issue_engagement",
            status=status,
            current_value=f"{issue_count} issues",
            recommendation=(
                ""
                if issue_count >= 3
                else (
                    "Engage with issues on ML/AI projects to show "
                    "thoughtful community participation."
                )
            ),
        )
    )

    return signals


# ---------------------------------------------------------------------------
# README signals
# ---------------------------------------------------------------------------


def _assess_readme(profile: GitHubProfile) -> list[ProfileSignal]:
    """Assess whether the profile README exists and has key sections."""
    signals: list[ProfileSignal] = []

    # Check for a profile README repo (username/username)
    readme_repo = any(r.name.lower() == profile.username.lower() for r in profile.repos)

    if readme_repo:
        signals.append(
            ProfileSignal(
                category="readme",
                name="exists",
                status="strong",
                current_value="profile README repo exists",
                recommendation="",
            )
        )
    else:
        signals.append(
            ProfileSignal(
                category="readme",
                name="exists",
                status="missing",
                current_value="no profile README",
                recommendation=(
                    f"Create a {profile.username}/{profile.username} "
                    "repository with a README.md to showcase your profile."
                ),
            )
        )

    # We cannot read README content from the data model, so we note
    # that section quality is unknown without the actual file.
    signals.append(
        ProfileSignal(
            category="readme",
            name="sections",
            status="present" if readme_repo else "missing",
            current_value="unknown (generate with this tool)",
            recommendation=(
                "Use 'careeros career github profile' to generate "
                "a README with About, Tech Stack, and Featured Projects."
            ),
        )
    )

    return signals


# ---------------------------------------------------------------------------
# Social signals
# ---------------------------------------------------------------------------


def _assess_social(profile: GitHubProfile) -> list[ProfileSignal]:
    """Assess social/network signals."""
    signals: list[ProfileSignal] = []

    # Followers/following ratio
    followers = profile.followers
    following = profile.following
    if followers >= 50:
        status = "strong"
    elif followers >= 10:
        status = "present"
    elif followers >= 1:
        status = "weak"
    else:
        status = "missing"

    ratio_str = f"{followers}/{following}" if following > 0 else f"{followers}/0"
    signals.append(
        ProfileSignal(
            category="social",
            name="followers_ratio",
            status=status,
            current_value=f"{ratio_str} (followers/following)",
            recommendation=(
                ""
                if followers >= 10
                else (
                    "Grow your follower count by contributing to "
                    "popular ML/AI projects and sharing your work."
                )
            ),
        )
    )

    # ML community connections (inferred from starred repos)
    ml_stars = [
        s
        for s in profile.starred_repos
        if any(kw in s.lower() for kw in ("ml", "ai", "learn", "torch", "tensor"))
    ]
    if len(ml_stars) >= 10:
        status = "strong"
    elif len(ml_stars) >= 3:
        status = "present"
    elif len(ml_stars) >= 1:
        status = "weak"
    else:
        status = "missing"
    signals.append(
        ProfileSignal(
            category="social",
            name="ml_community",
            status=status,
            current_value=f"{len(ml_stars)} ML-related starred repos",
            recommendation=(
                ""
                if len(ml_stars) >= 3
                else (
                    "Star and engage with popular ML/AI repositories "
                    "to signal community involvement."
                )
            ),
        )
    )

    return signals


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_STATUS_SCORES: dict[str, int] = {
    "strong": 100,
    "present": 60,
    "weak": 30,
    "missing": 0,
}


def _compute_overall_score(signals: list[ProfileSignal]) -> int:
    """Compute a weighted overall score from 0-100."""
    category_scores: dict[str, list[int]] = {}
    for signal in signals:
        scores = category_scores.setdefault(signal.category, [])
        scores.append(_STATUS_SCORES.get(signal.status, 0))

    if not category_scores:
        return 0

    weighted_total = 0.0
    weight_total = 0.0
    for category, scores in category_scores.items():
        weight = _CATEGORY_WEIGHTS.get(category, 0.1)
        avg = sum(scores) / len(scores) if scores else 0
        weighted_total += avg * weight
        weight_total += weight

    if weight_total == 0:
        return 0
    return min(100, max(0, round(weighted_total / weight_total)))


def _extract_strengths(signals: list[ProfileSignal]) -> list[str]:
    """Extract top strengths from strong signals."""
    return [
        f"{s.category}: {s.name} ({s.current_value})"
        for s in signals
        if s.status == "strong"
    ][:5]


def _extract_gaps(signals: list[ProfileSignal]) -> list[str]:
    """Extract critical gaps from missing signals."""
    return [
        f"{s.category}: {s.name} -- {s.recommendation}"
        for s in signals
        if s.status == "missing" and s.recommendation
    ][:5]


# ---------------------------------------------------------------------------
# ML repo detection helper
# ---------------------------------------------------------------------------


def _find_ml_repos(profile: GitHubProfile) -> list[str]:
    """Find repos that appear ML/AI-relevant."""
    ml_repos: list[str] = []
    for repo in profile.repos:
        # Check topics
        if any(t.lower() in _ML_REPO_TOPICS for t in repo.topics):
            ml_repos.append(repo.name)
            continue
        # Check language
        if repo.language and repo.language.lower() in _ML_LANGUAGES:
            # Also check description or name for ML hints
            name_desc = f"{repo.name} {repo.description}".lower()
            if any(kw in name_desc for kw in _ML_AI_KEYWORDS):
                ml_repos.append(repo.name)
                continue
        # Check description alone
        desc_lower = repo.description.lower() if repo.description else ""
        if any(kw in desc_lower for kw in _ML_AI_KEYWORDS):
            ml_repos.append(repo.name)
    return ml_repos


# ---------------------------------------------------------------------------
# README generation
# ---------------------------------------------------------------------------


def generate_readme(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
    analysis: DeveloperAnalysis | None = None,
) -> str:
    """Generate GitHub profile README.md content.

    The generated README positions the developer for ML/AI engineering
    roles at enterprise scale using simple markdown (no external badge
    services).

    Parameters
    ----------
    profile:
        The GitHub profile data.
    assessment:
        The profile readiness assessment.
    analysis:
        Optional developer analysis for richer content.
    """
    sections: list[str] = []

    sections.append(_readme_header(profile))
    sections.append(_readme_about(profile, assessment))
    sections.append(_readme_current_focus(profile, analysis))
    sections.append(_readme_tech_stack(profile, analysis))
    sections.append(_readme_featured_projects(profile, analysis))
    sections.append(_readme_connect(profile))

    return "\n\n".join(s for s in sections if s) + "\n"


def _readme_header(profile: GitHubProfile) -> str:
    """Generate the README header section."""
    name = profile.name or profile.username
    lines = [f"# Hi, I'm {name} :wave:"]

    if profile.bio:
        lines.append("")
        lines.append(f"**{profile.bio}**")

    return "\n".join(lines)


def _readme_about(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
) -> str:
    """Generate the About section with ML/AI positioning."""
    lines = ["## About"]

    # Build a positioning statement from profile data
    parts: list[str] = []
    if profile.name:
        parts.append(f"I'm {profile.name}")
    else:
        parts.append(f"I'm {profile.username}")

    if profile.company:
        parts.append(f"at **{profile.company}**")

    if profile.location:
        parts.append(f"based in **{profile.location}**")

    # Add ML/AI positioning if we detect it
    bio_lower = (profile.bio or "").lower()
    has_ml = any(kw in bio_lower for kw in _ML_AI_KEYWORDS)
    if has_ml:
        parts.append("focused on building ML/AI systems at enterprise scale")
    else:
        parts.append("building software that solves problems at scale")

    statement = ", ".join(parts) + "."
    lines.append("")
    lines.append(statement)

    # Add strengths summary
    if assessment.top_strengths:
        lines.append("")
        lines.append("**Strengths:**")
        for strength in assessment.top_strengths[:3]:
            lines.append(f"- {strength}")

    return "\n".join(lines)


def _readme_current_focus(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis | None,
) -> str:
    """Generate the Current Focus section."""
    lines = ["## Current Focus"]

    focus_items: list[str] = []

    # Use analysis milestones and recent activity if available
    if analysis and analysis.activity_periods:
        recent = analysis.activity_periods[-1]
        if recent.primary_languages:
            langs = ", ".join(recent.primary_languages[:3])
            focus_items.append(f"Active development in **{langs}**")
        if recent.repos_active:
            repo_names = ", ".join(recent.repos_active[:3])
            focus_items.append(f"Contributing to: {repo_names}")

    # Fall back to recent repos from profile
    if not focus_items:
        recent_repos = sorted(
            [r for r in profile.repos if r.pushed_at],
            key=lambda r: r.pushed_at,
            reverse=True,
        )[:3]
        for repo in recent_repos:
            desc = f" -- {repo.description}" if repo.description else ""
            focus_items.append(f"**{repo.name}**{desc}")

    if not focus_items:
        focus_items.append("Exploring new opportunities in ML/AI engineering")

    lines.append("")
    for item in focus_items:
        lines.append(f"- {item}")

    return "\n".join(lines)


def _readme_tech_stack(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis | None,
) -> str:
    """Generate the Tech Stack section with simple markdown badges."""
    lines = ["## Tech Stack"]

    # Collect languages from profile and analysis
    languages: list[str] = []
    if analysis and analysis.primary_languages:
        languages = list(analysis.primary_languages[:10])
    else:
        # Infer from repos
        lang_counts: dict[str, int] = {}
        for repo in profile.repos:
            if repo.language:
                lang_lower = repo.language.lower()
                lang_counts[lang_lower] = lang_counts.get(lang_lower, 0) + 1
            for lang, byte_count in repo.languages.items():
                lang_lower = lang.lower()
                lang_counts[lang_lower] = lang_counts.get(lang_lower, 0) + byte_count
        languages = sorted(lang_counts, key=lambda k: lang_counts[k], reverse=True)[:10]

    # Collect skills/tools from analysis
    skills: list[str] = []
    if analysis and analysis.skills_extracted:
        skills = [
            s
            for s in analysis.skills_extracted
            if s.lower() not in {lang.lower() for lang in languages}
        ][:10]

    if languages:
        lines.append("")
        lines.append("**Languages:**")
        badges = []
        for lang in languages:
            badge = _TECH_BADGES.get(lang.lower(), f"`{lang}`")
            badges.append(badge)
        lines.append(" ".join(badges))

    if skills:
        lines.append("")
        lines.append("**Tools & Frameworks:**")
        badges = []
        for skill in skills:
            badge = _TECH_BADGES.get(skill.lower(), f"`{skill}`")
            badges.append(badge)
        lines.append(" ".join(badges))

    if not languages and not skills:
        lines.append("")
        lines.append(
            "*Tech stack data unavailable. Run `careeros career github fetch` first.*"
        )

    return "\n".join(lines)


def _readme_featured_projects(
    profile: GitHubProfile,
    analysis: DeveloperAnalysis | None,
) -> str:
    """Generate the Featured Projects section."""
    lines = ["## Featured Projects"]

    # Prefer pinned repos, then top repos by stars/commits
    featured: list[tuple[str, str, str]] = []  # (name, description, url)

    # Start with pinned repos
    pinned_set = {p.lower() for p in profile.pinned_repos}
    for repo in profile.repos:
        if repo.name.lower() in pinned_set:
            featured.append((repo.name, repo.description, repo.url))

    # Fill with top repos by stars if not enough pinned
    if len(featured) < 6:
        remaining = [
            r
            for r in profile.repos
            if r.name.lower() not in pinned_set and not r.is_fork
        ]
        # Sort by stars, then by pushed_at
        remaining.sort(
            key=lambda r: (r.stars, r.pushed_at or ""),
            reverse=True,
        )
        for repo in remaining[: 6 - len(featured)]:
            featured.append((repo.name, repo.description, repo.url))

    # If analysis provides top repos by commits, prioritize those
    if analysis and analysis.top_repos_by_commits and not featured:
        top_names = {name for name, _ in analysis.top_repos_by_commits[:6]}
        for repo in profile.repos:
            if repo.name in top_names:
                featured.append((repo.name, repo.description, repo.url))

    if featured:
        lines.append("")
        lines.append("| Project | Description |")
        lines.append("|---------|-------------|")
        for name, desc, url in featured[:6]:
            link = f"[{name}]({url})" if url else f"**{name}**"
            safe_desc = desc.replace("|", "/") if desc else ""
            lines.append(f"| {link} | {safe_desc} |")
    else:
        lines.append("")
        lines.append(
            "*No featured projects yet. "
            "Create and pin repositories to showcase your work.*"
        )

    return "\n".join(lines)


def _readme_connect(profile: GitHubProfile) -> str:
    """Generate the Connect section with social links."""
    lines = ["## Connect"]
    links: list[str] = []

    links.append(
        f"- GitHub: [github.com/{profile.username}]"
        f"(https://github.com/{profile.username})"
    )

    if profile.blog:
        blog_url = profile.blog
        if not blog_url.startswith("http"):
            blog_url = f"https://{blog_url}"
        lines.append("")
        links.append(f"- Blog: [{profile.blog}]({blog_url})")

    if profile.twitter:
        links.append(
            f"- Twitter: [@{profile.twitter}](https://twitter.com/{profile.twitter})"
        )

    lines.append("")
    lines.extend(links)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# File writer
# ---------------------------------------------------------------------------


def write_readme(content: str, output: Path) -> Path:
    """Write README content to the specified path.

    Creates parent directories if needed.  Returns the resolved
    path of the written file.
    """
    output = Path(output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    return output
