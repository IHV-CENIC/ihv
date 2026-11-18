"""Packaging tests for failure-alert package imports and ConfigMap runtime assets."""

from __future__ import annotations

import subprocess
from importlib.util import find_spec
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_alert_helper_uses_only_the_scripts_package_contract() -> None:
    """Keep the alert family on package imports and ConfigMap package staging."""

    configmap_manifest = (
        REPO_ROOT / "notebooks" / "k8s" / "k8s-failure-logging-scripts.configmap.yaml"
    ).read_text(encoding="utf-8")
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
    assert "  __init__.py: |" in configmap_manifest
    assert "  environment.py: |" in configmap_manifest
    assert "  json_helpers.py: |" in configmap_manifest
    assert "  failure_log_python_commands.py: |" in configmap_manifest
    assert "  failure_log_upload_settings.py: |" in configmap_manifest
    assert "  k8s_service_account.py: |" in configmap_manifest
    assert "  k8s_failure_alert_audit.py: |" in configmap_manifest
    assert "  k8s_failure_capture_client.py: |" not in configmap_manifest
    assert "  k8s_failure_bundle_artifacts.py: |" in configmap_manifest
    assert "  k8s_failure_alert_notification.py: |" in configmap_manifest
    assert "  k8s_failure_alert_smtp.py: |" in configmap_manifest
    assert "  k8s_failure_alert_state_kubernetes.py: |" in configmap_manifest
    assert "  k8s_failure_alert_state_runtime.py: |" in configmap_manifest
    assert "  prometheus_alert_email_bridge.py: |" in configmap_manifest
    assert "  prometheus_alert_contract.py: |" in configmap_manifest
    assert "k8s.failure_logging.send_k8s_failure_alert" in configmap_manifest
    assert "from k8s_failure_alert_state import" not in configmap_manifest
    assert "from k8s_failure_capture import" not in configmap_manifest
    assert "from failure_log_upload import" not in configmap_manifest


def test_failure_logging_configmap_matches_every_declared_asset() -> None:
    """Keep the generated runtime byte-aligned with its direct source owners."""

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

    configmap_path = (
        REPO_ROOT / "notebooks" / "k8s" / "k8s-failure-logging-scripts.configmap.yaml"
    )
    configmap = yaml.safe_load(configmap_path.read_text(encoding="utf-8"))
    embedded_assets = configmap["data"]
    for relative_path in proc.stdout.splitlines():
        source_path = REPO_ROOT / relative_path
        assert embedded_assets[source_path.name] == source_path.read_text(encoding="utf-8")
