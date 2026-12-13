"""Keep the live and local catalog adapters apart, below the backend selector."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import forbidden_imports

ADAPTERS = ("ingestion.catalog.live", "ingestion.catalog.local")


@pytest.mark.parametrize(
    ("folder", "forbidden"),
    [
        ("ingestion/catalog/live", "ingestion.catalog.local"),
        ("ingestion/catalog/local", "ingestion.catalog.live"),
        ("ingestion/catalog/stac", "ingestion.catalog.live"),
        ("ingestion/catalog/stac", "ingestion.catalog.local"),
    ],
)
def test_adapter_folders_stay_apart(folder: str, forbidden: str) -> None:
    """PostGIS and filesystem code never share modules, and the STAC model serves both."""
    assert forbidden_imports([folder], forbidden) == {}


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_only_the_backend_selector_imports_an_adapter(adapter: str) -> None:
    """The root modules serve both adapters. Only ``catalog_backends.py`` picks one."""
    found = forbidden_imports(["ingestion/catalog"], adapter)
    offenders = {
        path: names
        for path, names in found.items()
        if path != "ingestion/catalog/catalog_backends.py"
        and not path.startswith(("ingestion/catalog/live/", "ingestion/catalog/local/"))
    }
    assert offenders == {}
