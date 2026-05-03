"""Profile variant generation from the career knowledge base."""

from __future__ import annotations

from .generator import generate_profiles
from .lenses import LENSES, ProfileLens

__all__ = ["LENSES", "ProfileLens", "generate_profiles"]
