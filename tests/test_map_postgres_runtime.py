"""Regression coverage for shared map PostgreSQL repository lifecycle helpers."""

from __future__ import annotations

import pytest

from map.postgres_runtime import initialize_repository


class Repository:
    """Record initialization and closure for lifecycle tests."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        self.failure = failure
        self.calls: list[str] = []

    def initialize(self) -> None:
        """Record initialization and raise the configured failure when present."""

        self.calls.append("initialize")
        if self.failure is not None:
            raise self.failure

    def close(self) -> None:
        """Record connection closure."""

        self.calls.append("close")


def test_initialize_repository_closes_after_success() -> None:
    """Release the process-owned connection after schema initialization."""

    repository = Repository()

    initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]


def test_initialize_repository_closes_before_propagating_failure() -> None:
    """Retain init-container failure behavior without leaking its connection."""

    repository = Repository(failure=RuntimeError("schema rejected"))

    with pytest.raises(RuntimeError, match="schema rejected"):
        initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]
