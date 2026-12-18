"""Fixtures shared by the development tool tests."""

from __future__ import annotations

import pytest

from tests.support.git_repository_support import GitRepository, isolated_git_repository


@pytest.fixture
def git_repository(monkeypatch: pytest.MonkeyPatch) -> GitRepository:
    """Return a factory for temporary Git repositories, isolated from any outer Git state."""

    return isolated_git_repository(monkeypatch)
