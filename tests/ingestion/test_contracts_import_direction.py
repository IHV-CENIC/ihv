"""Keep the ingestion contracts the lowest ingestion layer."""

from __future__ import annotations

from tests.support.python_import_support import REPO_ROOT, forbidden_imports


def test_contracts_import_no_other_ingestion_package() -> None:
    """Other ingestion packages import the contracts, never the reverse."""
    packages = sorted(
        path.name
        for path in (REPO_ROOT / "ingestion").iterdir()
        if path.is_dir() and path.name not in {"contracts", "__pycache__"}
    )
    assert "sorting" in packages
    offenders = {
        package: found
        for package in packages
        if (found := forbidden_imports(["ingestion/contracts"], f"ingestion.{package}"))
    }
    assert offenders == {}
