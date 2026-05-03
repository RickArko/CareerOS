"""Job board source adapters."""

from __future__ import annotations

# Import concrete sources to trigger registration.
from . import ashby as _ashby  # noqa: F401
from . import greenhouse as _greenhouse  # noqa: F401
from . import lever as _lever  # noqa: F401
from .base import (
    JobSource,
    SourceError,
    get_source,
    list_sources,
    register_source,
)

__all__ = [
    "JobSource",
    "SourceError",
    "get_source",
    "list_sources",
    "register_source",
]
