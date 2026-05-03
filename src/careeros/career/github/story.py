"""Developer story narrative generation from GitHub analysis data.

Generates a structured markdown document ("Developer Story") from
``DeveloperAnalysis`` and ``GitHubProfile`` data.  Pure string
templating -- no LLM or network calls.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from careeros.config import owner_dir

if TYPE_CHECKING:
    from .models import (
        ActivityPeriod,
        DeveloperAnalysis,
        GitHubProfile,
        GrowthMilestone,
        LanguageTrend,
    )

# ---------------------------------------------------------------------------
# Skill categorisation (mirrors techstack.py categories)
# ---------------------------------------------------------------------------

_LANGUAGE_NAMES = {
    "python",
    "typescript",
    "javascript",
    "rust",
    "go",
    "java",
    "c",
    "c++",
    "c#",
    "ruby",
    "swift",
    "kotlin",
    "scala",
    "haskell",
    "elixir",
    "shell",
    "bash",
    "lua",
    "perl",
    "r",
    "julia",
    "dart",
    "php",
    "objective-c",
    "zig",
    "ocaml",
    "clojure",
    "erlang",
    "html",
    "css",
    "scss",
    "markdown",
    "sql",
    "powershell",
    "makefile",
    "dockerfile",
}

_FRAMEWORK_NAMES = {
    "React",
    "Vue.js",
    "Angular",
    "FastAPI",
    "Django",
    "Flask",
    "Machine Learning",
    "Deep Learning",
    "PyTorch",
    "TensorFlow",
    "scikit-learn",
    "Streamlit",
    "Gradio",
    "Typer",
    "Pydantic",
    "SQLAlchemy",
    "pandas",
    "numpy",
    "Express",
    "Spring",
    "Rails",
    "Next.js",
}

_TOOL_NAMES = {
    "Docker",
    "Git",
    "PostgreSQL",
    "SQLite",
    "Redis",
    "MongoDB",
    "Terraform",
    "Ansible",
    "Webpack",
    "Vite",
    "CI/CD",
    "pre-commit",
    "ruff",
    "mypy",
    "Jupyter",
}

_PLATFORM_NAMES = {
    "AWS",
    "GCP",
    "Azure",
    "Kubernetes",
    "Heroku",
    "Vercel",
    "Linux",
    "GitHub Actions",
    "GitLab CI",
}


def _classify_skill(skill: str) -> str:
    """Classify a skill string into a category."""
    if skill.lower() in _LANGUAGE_NAMES:
        return "Languages"
    if skill in _FRAMEWORK_NAMES:
        return "Frameworks & Libraries"
    if skill in _TOOL_NAMES:
        return "Tools"
    if skill in _PLATFORM_NAMES:
        return "Platforms"
    return "Other"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_story(
    analysis: DeveloperAnalysis,
    profile: GitHubProfile,
) -> str:
    """Generate a full developer story as a markdown string.

    Sections:
    1. Overview
    2. Journey Timeline
    3. Technical Evolution
    4. Key Milestones
    5. Top Projects
    6. Skills Profile
    """
    now = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
    username = analysis.username or profile.username or "Developer"

    lines: list[str] = []

    # Frontmatter
    lines.extend(
        [
            "---",
            f'title: "Developer Story: {username}"',
            "kind: story",
            "source: github",
            "tags: [github, developer-story, narrative]",
            f'generated_at: "{now}"',
            "---",
            "",
        ]
    )

    # Title
    lines.append(f"# Developer Story: {username}")
    lines.append("")

    # 1. Overview
    lines.extend(_render_overview(analysis, profile))

    # 2. Journey Timeline
    lines.extend(_render_timeline(analysis.activity_periods))

    # 3. Technical Evolution
    lines.extend(_render_technical_evolution(analysis.language_trends))

    # 4. Key Milestones
    lines.extend(_render_milestones(analysis.milestones))

    # 5. Top Projects
    lines.extend(_render_top_projects(analysis, profile))

    # 6. Skills Profile
    lines.extend(_render_skills_profile(analysis.skills_extracted))

    return "\n".join(lines)


def write_story(
    story_md: str,
    root: Path,
    mode: str = "skip",
) -> Path | None:
    """Write story markdown to ``db/<owner>/github/developer-story.md``.

    Parameters
    ----------
    story_md:
        The rendered markdown content.
    root:
        The ``db/`` root directory.
    mode:
        ``"skip"`` to avoid overwriting, ``"overwrite"`` to replace.

    Returns
    -------
    Path | None
        The written file path, or ``None`` if skipped.
    """
    out_path = owner_dir(root) / "github" / "developer-story.md"

    if out_path.exists() and mode == "skip":
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(story_md, encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------


def _render_overview(
    analysis: DeveloperAnalysis,
    profile: GitHubProfile,
) -> list[str]:
    """Render the overview section."""
    lines = ["## Overview", ""]

    if not analysis.active_since and analysis.total_repos == 0:
        lines.append("No activity data available.")
        lines.append("")
        return lines

    n_languages = len(analysis.primary_languages)
    lang_label = (
        ", ".join(analysis.primary_languages[:5]) if n_languages else "no languages"
    )

    parts: list[str] = []
    if analysis.active_since:
        parts.append(f"Active since {analysis.active_since}")
    parts.append(f"{analysis.total_repos} repos")
    parts.append(f"{analysis.total_commits} commits")
    parts.append(f"across {n_languages} languages ({lang_label})")

    lines.append(", ".join(parts) + ".")

    if analysis.total_prs:
        lines.append(f"Contributed {analysis.total_prs} pull requests.")

    if profile.bio:
        lines.append("")
        lines.append(f"> {profile.bio}")

    lines.append("")
    return lines


def _render_timeline(periods: list[ActivityPeriod]) -> list[str]:
    """Render the journey timeline section."""
    lines = ["## Journey Timeline", ""]

    if not periods:
        lines.append("No activity periods recorded.")
        lines.append("")
        return lines

    for period in periods:
        label = period.label or "Active development"
        lang_info = ""
        if period.primary_languages:
            lang_info = " | " + ", ".join(
                lang.title() for lang in period.primary_languages[:3]
            )

        stats_parts: list[str] = []
        if period.commits:
            stats_parts.append(f"{period.commits} commits")
        if period.prs:
            stats_parts.append(f"{period.prs} PRs")
        if period.issues:
            stats_parts.append(f"{period.issues} issues")
        stats = " | ".join(stats_parts) if stats_parts else "activity recorded"

        repos_info = ""
        if period.repos_active:
            repos_info = f" in {', '.join(period.repos_active[:3])}"
            if len(period.repos_active) > 3:
                repos_info += f" (+{len(period.repos_active) - 3} more)"

        lines.append(
            f"- **{period.start} to {period.end}** -- "
            f"{label}{lang_info}: {stats}{repos_info}"
        )

    lines.append("")
    return lines


def _render_technical_evolution(trends: list[LanguageTrend]) -> list[str]:
    """Render the technical evolution section."""
    lines = ["## Technical Evolution", ""]

    if not trends:
        lines.append("No language data available.")
        lines.append("")
        return lines

    for trend in trends:
        commits_info = f"{trend.commit_count} commits" if trend.commit_count else ""
        bytes_info = _format_bytes(trend.bytes_total) if trend.bytes_total else ""

        detail_parts = [p for p in (commits_info, bytes_info) if p]
        detail = " | ".join(detail_parts) if detail_parts else "detected"

        date_range = ""
        if trend.first_seen and trend.last_seen:
            date_range = f" ({trend.first_seen} to {trend.last_seen})"
        elif trend.first_seen:
            date_range = f" (since {trend.first_seen})"

        lines.append(f"- **{trend.language.title()}**{date_range}: {detail}")

    lines.append("")
    return lines


def _render_milestones(milestones: list[GrowthMilestone]) -> list[str]:
    """Render the key milestones section."""
    lines = ["## Key Milestones", ""]

    if not milestones:
        lines.append("No milestones identified.")
        lines.append("")
        return lines

    for milestone in milestones:
        type_label = _milestone_type_label(milestone.type)
        lines.append(f"- **{milestone.date}** [{type_label}] {milestone.description}")

    lines.append("")
    return lines


def _render_top_projects(
    analysis: DeveloperAnalysis,
    profile: GitHubProfile,
) -> list[str]:
    """Render the top projects section."""
    lines = ["## Top Projects", ""]

    if not analysis.top_repos_by_commits and not profile.repos:
        lines.append("No project data available.")
        lines.append("")
        return lines

    # Build a lookup from repo name to GitHubRepo for rich info
    repo_lookup = {repo.name: repo for repo in profile.repos}

    # Use top repos by commits if available, else fall back to all repos
    if analysis.top_repos_by_commits:
        project_list = analysis.top_repos_by_commits[:10]
    else:
        project_list = [(repo.name, 0) for repo in profile.repos[:10]]

    for repo_name, commit_count in project_list:
        repo = repo_lookup.get(repo_name)
        if repo:
            desc = repo.description or "No description"
            lang = repo.language or "Unknown"
            stars = repo.stars

            parts = [f"language: {lang}"]
            if stars:
                parts.append(f"{stars} stars")
            if commit_count:
                parts.append(f"{commit_count} commits")
            if repo.topics:
                parts.append(f"tags: {', '.join(repo.topics[:5])}")

            detail = " | ".join(parts)
            lines.append(f"- **{repo_name}** -- {desc} ({detail})")
        else:
            detail = f"{commit_count} commits" if commit_count else ""
            lines.append(f"- **{repo_name}** ({detail})")

    lines.append("")
    return lines


def _render_skills_profile(skills: list[str]) -> list[str]:
    """Render the skills profile section, grouped by category."""
    lines = ["## Skills Profile", ""]

    if not skills:
        lines.append("No skills data extracted.")
        lines.append("")
        return lines

    # Group skills by category
    grouped: dict[str, list[str]] = {}
    for skill in skills:
        category = _classify_skill(skill)
        grouped.setdefault(category, []).append(skill)

    # Render in a stable order
    category_order = [
        "Languages",
        "Frameworks & Libraries",
        "Tools",
        "Platforms",
        "Other",
    ]
    for category in category_order:
        skill_list = grouped.get(category)
        if not skill_list:
            continue
        lines.append(f"### {category}")
        lines.append("")
        lines.append(", ".join(sorted(skill_list)))
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _milestone_type_label(milestone_type: str) -> str:
    """Map milestone type to a human-readable label."""
    labels = {
        "first_commit": "First Commit",
        "new_language": "New Language",
        "first_pr": "First PR",
        "oss_contribution": "OSS Contribution",
    }
    return labels.get(milestone_type, milestone_type.replace("_", " ").title())


def _format_bytes(n: int) -> str:
    """Format byte count to human-readable string."""
    if n == 0:
        return ""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"
