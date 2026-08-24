"""Share lifecycle primitives for map-owned PostgreSQL repositories."""

from __future__ import annotations

from typing import Protocol


class InitializableRepository(Protocol):
    """Repository surface required by additive schema init containers."""

    def initialize(self) -> None:
        """Create or update the repository-owned schema."""

    def close(self) -> None:
        """Release the process-owned database connection."""


def initialize_repository(repository: InitializableRepository) -> None:
    """Initialize one repository and always release its connection.

    Args:
        repository: Service-specific repository owning an additive schema initializer.

    Returns:
        ``None`` after schema initialization completes.

    Raises:
        Exception: Propagates initialization failures after closing the repository.
    """

    try:
        repository.initialize()
    finally:
        repository.close()


__all__ = ["initialize_repository"]
