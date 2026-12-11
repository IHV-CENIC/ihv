"""Keep the ingestion packages outside Dagster independent of the Dagster adapters."""

from __future__ import annotations

from tests.support.python_import_support import REPO_ROOT, forbidden_imports


def test_ingestion_packages_do_not_import_the_dagster_adapters() -> None:
    """Dagster jobs depend on the other ingestion packages, never the reverse."""
    folders = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / "ingestion").iterdir()
        if path.is_dir() and path.name not in {"dagster", "__pycache__"}
    )
    assert "ingestion/intake" in folders
    assert forbidden_imports(folders, "ingestion.dagster") == {}
