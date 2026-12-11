"""Keep one-way imports between ingestion packages that we separated."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import forbidden_imports

# Each pair is (user, provider): the user package imports the provider, never the reverse.
ONE_WAY = [
    ("catalog", "spatial"),
    ("intake", "media"),
    ("intake", "spatial"),
    ("media", "spatial"),
    ("media", "storage"),
    ("review", "media"),
    ("sorter", "spatial"),
    ("sorting", "intake"),
    ("sorting", "media"),
    ("sorting", "storage"),
    ("workflows", "catalog"),
]


@pytest.mark.parametrize(("user", "provider"), ONE_WAY)
def test_provider_package_does_not_import_its_user(user: str, provider: str) -> None:
    """A provider package never imports a package that builds on it."""
    assert forbidden_imports([f"ingestion/{provider}"], f"ingestion.{user}") == {}
