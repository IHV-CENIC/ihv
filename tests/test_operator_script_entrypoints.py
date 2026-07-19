"""Regression coverage for explicit operator-script package imports."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
OPERATOR_MODULES_WITH_RETIRED_BOOTSTRAP = (
    "scripts.dev.audit_cluster",
    "scripts.dev.check_registry_access",
    "scripts.dev.gitlab_registry_v2_probe",
    "scripts.list_nextcloud_share",
    "scripts.retry_k8s_job",
)
BUILD_PROBE_SCRIPTS = (
    "map/scripts/build_field_capture_image_in_k8s.sh",
    "map/scripts/build_frontend_image_in_k8s.sh",
)


def test_operator_modules_do_not_restore_subprocess_bootstrap() -> None:
    """Keep operator commands on direct imports from the canonical subprocess owner."""

    bootstrap_path = REPO_ROOT / "scripts" / "subprocess_bootstrap.py"
    assert not bootstrap_path.exists()

    for module_name in OPERATOR_MODULES_WITH_RETIRED_BOOTSTRAP:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "subprocess_bootstrap" not in source
        assert "load_run_text_command" not in source
        assert "sys.path" not in source


def test_build_probe_scripts_declare_operator_package_paths() -> None:
    """Keep direct registry-probe execution explicit about both package roots."""

    expected_path = 'PYTHONPATH="${root}:${root}/mcp/src${PYTHONPATH:+:${PYTHONPATH}}"'
    for relative_path in BUILD_PROBE_SCRIPTS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert expected_path in source
