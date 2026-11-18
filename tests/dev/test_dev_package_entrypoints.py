"""Regression coverage for package-only development command entrypoints."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


DEV_MODULES_WITH_RETIRED_BOOTSTRAP = (
    "k8s.dev.audit_cluster",
    "dev.tools.audit_python_maintainability",
    "k8s.dev.check_k8s_resource_ratio",
    "k8s.dev.check_registry_access",
    "k8s.dev.gitlab_registry_diagnose",
    "k8s.dev.gitlab_registry_v2_probe",
)


def test_dev_modules_do_not_restore_direct_execution_bootstrap() -> None:
    """Keep development commands on package imports without path-mutating fallback code."""

    assert find_spec("dev.direct_script_bootstrap") is None

    for module_name in DEV_MODULES_WITH_RETIRED_BOOTSTRAP:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_repo_root" not in source

    registry_access_source = Path(find_spec("k8s.dev.check_registry_access").origin).read_text(
        encoding="utf-8"
    )
    assert "k8s.dev.gitlab_registry_v2_probe" in registry_access_source
    assert "gitlab_registry_v2_probe.py" not in registry_access_source
