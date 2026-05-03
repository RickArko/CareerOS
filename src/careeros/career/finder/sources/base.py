"""Source protocol and registry for job board adapters."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from ..models import DiscoveredJob, FinderConfig, SourceConfig


class SourceError(Exception):
    """Raised when a source adapter encounters an unrecoverable error."""


@runtime_checkable
class JobSource(Protocol):
    """Protocol that every job board adapter must satisfy."""

    @property
    def name(self) -> str: ...  # pragma: no cover

    def search(
        self,
        config: SourceConfig,
        finder_config: FinderConfig,
    ) -> list[DiscoveredJob]: ...  # pragma: no cover

    def validate_config(
        self, config: SourceConfig
    ) -> list[str]: ...  # pragma: no cover


_REGISTRY: dict[str, JobSource] = {}


def register_source(cls: type[JobSource]) -> type[JobSource]:
    """Class decorator that registers a source adapter in the global registry."""
    instance = cls()
    _REGISTRY[instance.name] = instance
    return cls


def get_source(name: str) -> JobSource:
    """Look up a registered source adapter by name."""
    try:
        return _REGISTRY[name]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise SourceError(f"Unknown source {name!r}. Available: {available}") from None


def list_sources() -> dict[str, JobSource]:
    """Return a copy of the source registry."""
    return dict(_REGISTRY)
