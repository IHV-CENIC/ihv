"""Structured transition tests for the Python failure-alert producer boundary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from k8s.failure_logging import k8s_failure_alert_monitor, send_k8s_failure_alert


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_structured_transition_request_owns_python_sender_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Persist direct Python requests without rebuilding sender CLI arguments."""

    state_file = tmp_path / "structured-alert-state.json"
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")

    transition = send_k8s_failure_alert.AlertTransition(
        resource_type="external-monitor",
        resource_name="prometheus-health",
        namespace="nrp-cluster",
        reason="Prometheus health check failed",
        exit_code="1",
        state_file=str(state_file),
    )

    assert send_k8s_failure_alert.send_transition(transition) == 0
    state = json.loads(state_file.read_text(encoding="utf-8"))
    record = next(iter(state["resources"].values()))
    assert {
        key: record[key]
        for key in (
            "namespace",
            "resource_type",
            "resource_name",
            "status",
            "last_exit_code",
            "last_reason",
        )
    } == {
        "namespace": "nrp-cluster",
        "resource_type": "external-monitor",
        "resource_name": "prometheus-health",
        "status": "failing",
        "last_exit_code": "1",
        "last_reason": "Prometheus health check failed",
    }
    assert isinstance(record["status_since"], str)
    assert isinstance(record["last_seen_at"], str)
    assert "FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled" in capsys.readouterr().err

    with pytest.raises(ValueError, match="unsupported alert transition status"):
        send_k8s_failure_alert.AlertTransition(
            resource_type="external-monitor",
            resource_name="prometheus-health",
            namespace="nrp-cluster",
            status="unknown",
        )


def test_python_monitors_use_the_structured_transition_boundary() -> None:
    """Keep Python alert producers off the sender's shell-oriented adapter."""

    assert send_k8s_failure_alert.__all__ == [
        "AlertTransition",
        "email_skip_reason",
        "main",
        "observed_at",
        "prepare_delivery_audit",
        "send_transition",
    ]
    assert k8s_failure_alert_monitor.__all__ == [
        "configure_file_alert_environment",
        "delivery_validation_requested",
        "send_transition_with_json_details",
        "send_delivery_validation_pair",
    ]
    for relative_path in (
        "sensors/chirpstack/local_archive/watchdog.py",
        "sensors/chirpstack/chirpstack_archive_deadman.py",
        "k8s/monitoring/external_cluster_monitor.py",
        "k8s/monitoring/prometheus_alert_email_bridge.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "AlertTransition(" in source
        assert "send_k8s_failure_alert.main(" not in source
        assert "from k8s.failure_logging.send_k8s_failure_alert import main" not in source

    for relative_path in (
        "sensors/chirpstack/local_archive/watchdog.py",
        "k8s/monitoring/external_cluster_monitor.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _configure_alert_environment" not in source
        assert "NamedTemporaryFile" not in source
        assert "configure_file_alert_environment" in source
        assert "send_check_delivery_validation_pair" in source
        assert "send_transition_with_json_details" in source

    deadman_source = (
        REPO_ROOT / "sensors/chirpstack/chirpstack_archive_deadman.py"
    ).read_text(encoding="utf-8")
    assert "tempfile" not in deadman_source
    assert "send_transition_with_json_details" in deadman_source

    prometheus_source = (
        REPO_ROOT / "k8s/monitoring/prometheus_alert_email_bridge.py"
    ).read_text(encoding="utf-8")
    assert "_write_alert_details" not in prometheus_source
    assert "ihv-prometheus-alerts-" not in prometheus_source
    assert "send_delivery_validation_pair" in prometheus_source
    assert "send_transition_with_json_details" in prometheus_source

    for relative_path in (
        "sensors/chirpstack/local_archive/watchdog.py",
        "k8s/monitoring/external_cluster_monitor.py",
        "k8s/monitoring/prometheus_alert_email_bridge.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _parse_args" not in source
        assert "delivery_validation_requested" in source
