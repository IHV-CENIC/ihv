"""Packaging tests for failure-alert package imports and image runtime assets."""

from __future__ import annotations

import subprocess
from importlib.util import find_spec
from pathlib import Path

from tests.support.native_image_context import unpack_native_context


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_alert_helper_uses_only_the_scripts_package_contract() -> None:
    """Keep the alert family on package imports and direct source owners."""

    package_imports = {
        "failure_log_python_commands.py": "DEFAULT_HELPER_MODULE =",
        "k8s_service_account.py": "class KubernetesServiceAccountClient:",
        "k8s_failure_alert_audit.py": "class AlertDeliveryAuditSettings:",
        "k8s_failure_bundle_artifacts.py": "def capture_pod_logs(",
        "k8s_failure_capture.py": "capture_pod_logs as _capture_pod_logs",
        "persist_k8s_failure_logs.py": "from k8s.failure_logging.k8s_failure_capture import",
        "k8s_failure_alert_notification.py": "class AlertMessageContext:",
        "k8s_failure_alert_smtp.py": "class SmtpSettings:",
        "k8s_failure_alert_state_runtime.py": "def load_transition_state(",
        "k8s_failure_alert_state.py": "from common.io.json_helpers import (",
        "prometheus_alert_contract.py": "def firing_alerts(",
        "prometheus_alert_email_bridge.py": "def run_bridge(",
        "send_k8s_failure_alert.py": "from k8s.failure_logging.k8s_failure_alert_state import",
        "k8s_failure_alert_state_kubernetes.py": (
            "from k8s.failure_logging.k8s_failure_alert_state import empty_state"
        ),
    }

    assert find_spec("send_k8s_failure_alert") is None
    for module_name, expected_import in package_imports.items():
        source = (
            REPO_ROOT
            / (
                "k8s/monitoring"
                if module_name.startswith("prometheus_")
                else "k8s/runtime"
                if module_name == "k8s_service_account.py"
                else "k8s/failure_logging"
            )
            / module_name
        ).read_text(encoding="utf-8")
        assert expected_import in source


def test_failure_logging_image_context_matches_every_declared_asset(tmp_path) -> None:
    """Keep the native image context byte-aligned with its direct source owners."""
    asset_owner = REPO_ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh"
    proc = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; failure_logging_asset_paths',
            "bash",
            str(asset_owner),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    declared_assets = proc.stdout.splitlines()
    assert len(declared_assets) == len(set(declared_assets))

    context = unpack_native_context(tmp_path, "failure-runtime")
    for relative_path in declared_assets:
        assert (context / relative_path).read_bytes() == (
            REPO_ROOT / relative_path
        ).read_bytes()
