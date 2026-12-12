"""Check both monitors at the shared check-send and delivery-validation boundary."""

from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

from sensors.chirpstack.local_archive import watchdog
from k8s.monitoring import monitor_checks
from k8s.monitoring import external_cluster_monitor as monitor
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition


@pytest.mark.parametrize(
    ("owner", "command", "resource_type", "summaries", "return_code"),
    [
        pytest.param(
            watchdog,
            "_validate_alert_delivery",
            "chirpstack-archive-watchdog",
            (
                "intentional watchdog failure/recovery email-path validation",
                "intentional watchdog email-path validation recovered",
            ),
            5,
            id="archive-watchdog",
        ),
        pytest.param(
            monitor,
            "_validate_delivery",
            "external-cluster-monitor",
            (
                "intentional external cluster-monitor failure validation",
                "intentional external cluster-monitor recovery validation",
            ),
            6,
            id="external-cluster-monitor",
        ),
    ],
)
def test_delivery_validation_delegates_the_labeled_pair(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    owner: ModuleType,
    command: str,
    resource_type: str,
    summaries: tuple[str, str],
    return_code: int,
) -> None:
    """Preserve each monitor's identity, diagnostics, and sender return code."""

    sender = Mock(return_value=return_code)
    monkeypatch.setattr(monitor_checks, "send_delivery_validation_pair", sender)

    assert getattr(owner, command)() == return_code
    sender.assert_called_once()
    failure, recovery = sender.call_args.args
    assert isinstance(failure, AlertTransition)
    assert isinstance(recovery, AlertTransition)
    assert (failure.status, recovery.status) == ("failing", "ok")
    namespace = "ihv-mac-studio" if owner is watchdog else "nrp-cluster"
    assert failure.namespace == recovery.namespace == namespace
    assert (failure.reason, recovery.reason) == summaries
    assert (failure.exit_code, recovery.exit_code) == ("1", "0")
    assert failure.state_file == recovery.state_file == ""
    assert capsys.readouterr().out == (
        '{"alert_delivery_validation": "failure-and-recovery-sent"}\n'
        if owner is watchdog
        else ""
    )
    assert failure.resource_type == recovery.resource_type == resource_type
    assert failure.resource_name == recovery.resource_name == "alert-delivery-validation"
    assert sender.call_args.kwargs == {
        "failure_details": {
            "name": "alert-delivery-validation",
            "ok": False,
            "summary": summaries[0],
            "details": {"synthetic": True},
        },
        "recovery_details": {
            "name": "alert-delivery-validation",
            "ok": True,
            "summary": summaries[1],
            "details": {"synthetic": True},
        },
    }


@pytest.mark.parametrize(
    ("owner", "config_field", "resource_type", "namespace", "returned"),
    [
        pytest.param(
            watchdog,
            "alert_state_file",
            "chirpstack-archive-watchdog",
            "ihv-mac-studio",
            None,
            id="archive-watchdog",
        ),
        pytest.param(
            monitor,
            "state_file",
            "external-cluster-monitor",
            "nrp-cluster",
            7,
            id="external-cluster-monitor",
        ),
    ],
)
@pytest.mark.parametrize("ok", [False, True])
def test_check_send_keeps_each_monitor_identity_and_return_policy(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    owner: ModuleType,
    config_field: str,
    resource_type: str,
    namespace: str,
    returned: int | None,
    ok: bool,
) -> None:
    """Send one check as its own transition, with the check as the JSON details."""

    sender = Mock(return_value=7)
    monkeypatch.setattr(monitor_checks, "send_transition_with_json_details", sender)
    state_file = tmp_path / "state" / "alerts.json"
    check = monitor_checks.CheckResult("disk", ok, "disk summary", {"used": 0.5})

    result = owner._send_check(SimpleNamespace(**{config_field: state_file}), check)

    assert result == returned
    (transition, details), _ = sender.call_args
    assert transition == AlertTransition(
        resource_type=resource_type,
        resource_name="disk",
        namespace=namespace,
        status="ok" if ok else "failing",
        reason="disk summary",
        exit_code="0" if ok else "1",
        state_file=str(state_file),
    )
    assert details == {
        "name": "disk",
        "ok": ok,
        "summary": "disk summary",
        "details": {"used": 0.5},
    }
    assert state_file.parent.is_dir() is (owner is monitor)
