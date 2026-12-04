"""Structured transition tests for the Python failure-alert producer boundary."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from k8s.failure_logging import send_k8s_failure_alert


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


def test_file_alert_environment_preserves_identity_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share local state/recovery policy without replacing explicit display identity."""

    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "old-backend")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "old-notifications")
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "old-recovery")
    monkeypatch.setenv("POD_NAME", "operator-name")
    monkeypatch.setenv("ALERT_EMAIL_SUBJECT_PREFIX", "[Operator]")

    send_k8s_failure_alert.configure_file_alert_environment(
        notifications_enabled=False,
        pod_name="default-name",
        subject_prefix="[Default]",
    )

    assert os.environ["FAILURE_ALERT_STATE_BACKEND"] == "file"
    assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"
    assert os.environ["SEND_RECOVERY_ALERTS"] == "1"
    assert os.environ["POD_NAME"] == "operator-name"
    assert os.environ["ALERT_EMAIL_SUBJECT_PREFIX"] == "[Operator]"

    monkeypatch.delenv("POD_NAME")
    monkeypatch.delenv("ALERT_EMAIL_SUBJECT_PREFIX")
    send_k8s_failure_alert.configure_file_alert_environment(
        notifications_enabled=True,
        pod_name="default-name",
        subject_prefix="[Default]",
    )

    assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "1"
    assert os.environ["POD_NAME"] == "default-name"
    assert os.environ["ALERT_EMAIL_SUBJECT_PREFIX"] == "[Default]"


def test_delivery_validation_parser_preserves_each_monitor_option() -> None:
    """Share the one-action parser without renaming either established CLI flag."""

    for option in ("--validate-alert-delivery", "--validate-delivery"):
        assert not send_k8s_failure_alert.delivery_validation_requested(
            [],
            description="test monitor",
            option=option,
            help_text="send a validation pair",
        )
        assert send_k8s_failure_alert.delivery_validation_requested(
            [option],
            description="test monitor",
            option=option,
            help_text="send a validation pair",
        )

    with pytest.raises(SystemExit):
        send_k8s_failure_alert.delivery_validation_requested(
            ["--unexpected"],
            description="test monitor",
            option="--validate-delivery",
            help_text="send a validation pair",
        )


def test_json_details_dispatch_owns_temporary_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Attach formatted diagnostics only for the duration of transition dispatch."""

    captured: dict[str, object] = {}

    def capture_transition(
        transition: send_k8s_failure_alert.AlertTransition,
    ) -> int:
        details_path = Path(transition.details_file)
        captured["path"] = details_path
        captured["exists_during_send"] = details_path.exists()
        captured["payload"] = json.loads(details_path.read_text(encoding="utf-8"))
        return 7

    monkeypatch.setattr(send_k8s_failure_alert, "send_transition", capture_transition)
    transition = send_k8s_failure_alert.AlertTransition(
        resource_type="local-monitor",
        resource_name="database-health",
        namespace="local",
        details_file=str(tmp_path / "replaced.json"),
    )

    result = send_k8s_failure_alert.send_transition_with_json_details(
        transition,
        {"ok": False, "summary": "database unavailable"},
    )

    assert result == 7
    assert captured["exists_during_send"] is True
    assert captured["payload"] == {"ok": False, "summary": "database unavailable"}
    details_path = captured["path"]
    assert isinstance(details_path, Path)
    assert not details_path.exists()


@pytest.mark.parametrize("failure_details", [None, {}, {"ok": False}])
@pytest.mark.parametrize("recovery_details", [None, {}, {"ok": True}])
@pytest.mark.parametrize("exit_codes", [(3, 7), (7, 3), (-3, -7)])
def test_delivery_validation_pair_isolates_state_and_restores_environment(
    monkeypatch: pytest.MonkeyPatch,
    failure_details: dict[str, object] | None,
    recovery_details: dict[str, object] | None,
    exit_codes: tuple[int, int],
) -> None:
    """Enable one intentional pair without leaking validation state or process settings."""

    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "kubernetes-annotation")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    monkeypatch.delenv("SEND_RECOVERY_ALERTS", raising=False)
    calls: list[send_k8s_failure_alert.AlertTransition] = []
    details: list[dict[str, object]] = []

    def capture_transition(
        transition: send_k8s_failure_alert.AlertTransition,
    ) -> int:
        assert os.environ["FAILURE_ALERT_STATE_BACKEND"] == "file"
        assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "1"
        assert os.environ["SEND_RECOVERY_ALERTS"] == "1"
        calls.append(transition)
        if transition.details_file:
            details.append(
                json.loads(Path(transition.details_file).read_text(encoding="utf-8"))
            )
        return exit_codes[len(calls) - 1]

    monkeypatch.setattr(send_k8s_failure_alert, "send_transition", capture_transition)
    failure = send_k8s_failure_alert.AlertTransition(
        resource_type="local-monitor-validation",
        resource_name="intentional-delivery-test",
        namespace="local",
        reason="intentional failure",
    )
    recovery = send_k8s_failure_alert.AlertTransition(
        resource_type=failure.resource_type,
        resource_name=failure.resource_name,
        namespace=failure.namespace,
        status="ok",
        reason="intentional recovery",
    )

    result = send_k8s_failure_alert.send_delivery_validation_pair(
        failure,
        recovery,
        failure_details=failure_details,
        recovery_details=recovery_details,
    )

    assert result == max(exit_codes)
    assert [transition.status for transition in calls] == ["failing", "ok"]
    assert calls[0].state_file == calls[1].state_file
    assert calls[0].state_file
    assert not Path(calls[0].state_file).parent.exists()
    assert details == [
        value for value in (failure_details, recovery_details) if value is not None
    ]
    assert os.environ["FAILURE_ALERT_STATE_BACKEND"] == "kubernetes-annotation"
    assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"
    assert "SEND_RECOVERY_ALERTS" not in os.environ


@pytest.mark.parametrize("failure_status", ["failing", "ok"])
def test_delivery_validation_pair_restores_environment_after_sender_error(
    monkeypatch: pytest.MonkeyPatch,
    failure_status: str,
) -> None:
    """Clean up isolated state and settings when either sender raises."""
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "kubernetes-annotation")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    monkeypatch.delenv("SEND_RECOVERY_ALERTS", raising=False)
    calls: list[send_k8s_failure_alert.AlertTransition] = []

    def fail_transition(transition: send_k8s_failure_alert.AlertTransition) -> int:
        calls.append(transition)
        assert Path(transition.state_file).parent.is_dir()
        if transition.status == failure_status:
            raise RuntimeError("sender failed")
        return 0

    monkeypatch.setattr(send_k8s_failure_alert, "send_transition", fail_transition)
    failing = send_k8s_failure_alert.AlertTransition("type", "name", "namespace")
    recovered = send_k8s_failure_alert.AlertTransition(
        "type", "name", "namespace", status="ok"
    )
    with pytest.raises(RuntimeError, match="sender failed"):
        send_k8s_failure_alert.send_delivery_validation_pair(failing, recovered)

    assert [call.status for call in calls] == (
        ["failing"] if failure_status == "failing" else ["failing", "ok"]
    )
    assert not Path(calls[0].state_file).parent.exists()
    assert os.environ["FAILURE_ALERT_STATE_BACKEND"] == "kubernetes-annotation"
    assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"
    assert "SEND_RECOVERY_ALERTS" not in os.environ


def test_delivery_validation_pair_rejects_reversed_states() -> None:
    """Require the delivery test to preserve failure-then-recovery ordering."""

    failing = send_k8s_failure_alert.AlertTransition("type", "name", "namespace")
    recovered = send_k8s_failure_alert.AlertTransition(
        "type", "name", "namespace", status="ok"
    )

    with pytest.raises(ValueError, match="begin with a failing"):
        send_k8s_failure_alert.send_delivery_validation_pair(recovered, recovered)
    with pytest.raises(ValueError, match="end with an OK"):
        send_k8s_failure_alert.send_delivery_validation_pair(failing, failing)


def test_python_monitors_use_the_structured_transition_boundary() -> None:
    """Keep Python alert producers off the sender's shell-oriented adapter."""

    assert send_k8s_failure_alert.__all__ == [
        "AlertTransition",
        "configure_file_alert_environment",
        "delivery_validation_requested",
        "email_skip_reason",
        "main",
        "observed_at",
        "prepare_delivery_audit",
        "send_delivery_validation_pair",
        "send_transition",
        "send_transition_with_json_details",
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
