"""LinkedIn profile data integration for the career knowledge base."""

from __future__ import annotations

from .compare import ProfileComparison, compare_profiles
from .mapper import map_profile
from .parser import LinkedInProfile, parse_linkedin_export
from .recommend import RecommendationReport, generate_recommendations

__all__ = [
    "LinkedInProfile",
    "ProfileComparison",
    "RecommendationReport",
    "compare_profiles",
    "generate_recommendations",
    "map_profile",
    "parse_linkedin_export",
]
