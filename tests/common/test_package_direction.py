"""Keep ``common/`` below every domain package."""

from __future__ import annotations

from tests.support.python_import_support import REPO_ROOT, forbidden_imports

# Top-level folders that hold no importable domain code.
NOT_DOMAINS = {"common", "node_modules", "tests", "tmp"}


def test_common_imports_no_domain_package() -> None:
    """Shared helpers import only the standard library, outside packages, and ``common``."""
    domains = sorted(
        path.name
        for path in REPO_ROOT.iterdir()
        if path.is_dir()
        and not path.name.startswith((".", "_"))
        and path.name not in NOT_DOMAINS
    )
    offenders = {
        domain: found for domain in domains if (found := forbidden_imports(["common"], domain))
    }

    assert "ingestion" in domains
    assert offenders == {}
