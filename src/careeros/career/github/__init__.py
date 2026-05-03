"""GitHub profile integration for the career knowledge base."""

from __future__ import annotations

from .analyzer import analyze_developer
from .mapper import enrich_repos, map_profile, merge_profile
from .models import (
    ActivityPeriod,
    DeveloperAnalysis,
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRecommendation,
    GitHubRepo,
    GrowthMilestone,
    LanguageTrend,
    ManagePlan,
    ProfileAction,
    ProfileAssessment,
    ProfileSignal,
    RecommendationSet,
)
from .profile import assess_profile, generate_readme, write_readme
from .recommend import build_recommendations, render_recommendations_markdown
from .story import generate_story, write_story

__all__ = [
    "ActivityPeriod",
    "DeveloperAnalysis",
    "GitHubCommit",
    "GitHubContribution",
    "GitHubProfile",
    "GitHubRecommendation",
    "GitHubRepo",
    "GrowthMilestone",
    "LanguageTrend",
    "ManagePlan",
    "ProfileAction",
    "ProfileAssessment",
    "ProfileSignal",
    "RecommendationSet",
    "analyze_developer",
    "assess_profile",
    "build_recommendations",
    "enrich_repos",
    "generate_readme",
    "generate_story",
    "map_profile",
    "merge_profile",
    "render_recommendations_markdown",
    "write_readme",
    "write_story",
]
