"""Keep the contracts and GPS packages the lowest ingestion layer."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import REPO_ROOT, forbidden_imports


@pytest.mark.parametrize("leaf", ["contracts", "gps"])
def test_leaf_packages_import_no_other_ingestion_package(leaf: str) -> None:
    """Other ingestion packages import the leaf packages, never the reverse."""
    packages = sorted(
        path.name
        for path in (REPO_ROOT / "ingestion").iterdir()
        if path.is_dir() and path.name not in {leaf, "__pycache__"}
    )
    assert "sorting" in packages
    offenders = {
        package: found
        for package in packages
        if (found := forbidden_imports([f"ingestion/{leaf}"], f"ingestion.{package}"))
    }
    assert offenders == {}
