"""Tests for the helpers that Python alert monitors use with the shared sender."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from k8s.failure_logging import k8s_failure_alert_monitor
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition


def test_file_alert_environment_preserves_identity_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share local state/recovery policy without replacing explicit display identity."""

    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "old-backend")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "old-notifications")
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "old-recovery")
    monkeypatch.setenv("POD_NAME", "operator-name")
    monkeypatch.setenv("ALERT_EMAIL_SUBJECT_PREFIX", "[Operator]")

    k8s_failure_alert_monitor.configure_file_alert_environment(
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
    k8s_failure_alert_monitor.configure_file_alert_environment(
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
        assert not k8s_failure_alert_monitor.delivery_validation_requested(
            [],
            description="test monitor",
            option=option,
            help_text="send a validation pair",
        )
        assert k8s_failure_alert_monitor.delivery_validation_requested(
            [option],
            description="test monitor",
            option=option,
            help_text="send a validation pair",
        )

    with pytest.raises(SystemExit):
        k8s_failure_alert_monitor.delivery_validation_requested(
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
        transition: AlertTransition,
    ) -> int:
        details_path = Path(transition.details_file)
        captured["path"] = details_path
        captured["exists_during_send"] = details_path.exists()
        captured["payload"] = json.loads(details_path.read_text(encoding="utf-8"))
        return 7

    monkeypatch.setattr(k8s_failure_alert_monitor, "send_transition", capture_transition)
    transition = AlertTransition(
        resource_type="local-monitor",
        resource_name="database-health",
        namespace="local",
        details_file=str(tmp_path / "replaced.json"),
    )

    result = k8s_failure_alert_monitor.send_transition_with_json_details(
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
    calls: list[AlertTransition] = []
    details: list[dict[str, object]] = []

    def capture_transition(
        transition: AlertTransition,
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

    monkeypatch.setattr(k8s_failure_alert_monitor, "send_transition", capture_transition)
    failure = AlertTransition(
        resource_type="local-monitor-validation",
        resource_name="intentional-delivery-test",
        namespace="local",
        reason="intentional failure",
    )
    recovery = AlertTransition(
        resource_type=failure.resource_type,
        resource_name=failure.resource_name,
        namespace=failure.namespace,
        status="ok",
        reason="intentional recovery",
    )

    result = k8s_failure_alert_monitor.send_delivery_validation_pair(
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
    calls: list[AlertTransition] = []

    def fail_transition(transition: AlertTransition) -> int:
        calls.append(transition)
        assert Path(transition.state_file).parent.is_dir()
        if transition.status == failure_status:
            raise RuntimeError("sender failed")
        return 0

    monkeypatch.setattr(k8s_failure_alert_monitor, "send_transition", fail_transition)
    failing = AlertTransition("type", "name", "namespace")
    recovered = AlertTransition("type", "name", "namespace", status="ok")
    with pytest.raises(RuntimeError, match="sender failed"):
        k8s_failure_alert_monitor.send_delivery_validation_pair(failing, recovered)

    assert [call.status for call in calls] == (
        ["failing"] if failure_status == "failing" else ["failing", "ok"]
    )
    assert not Path(calls[0].state_file).parent.exists()
    assert os.environ["FAILURE_ALERT_STATE_BACKEND"] == "kubernetes-annotation"
    assert os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"
    assert "SEND_RECOVERY_ALERTS" not in os.environ


def test_delivery_validation_pair_rejects_reversed_states() -> None:
    """Require the delivery test to preserve failure-then-recovery ordering."""

    failing = AlertTransition("type", "name", "namespace")
    recovered = AlertTransition("type", "name", "namespace", status="ok")

    with pytest.raises(ValueError, match="begin with a failing"):
        k8s_failure_alert_monitor.send_delivery_validation_pair(recovered, recovered)
    with pytest.raises(ValueError, match="end with an OK"):
        k8s_failure_alert_monitor.send_delivery_validation_pair(failing, failing)
