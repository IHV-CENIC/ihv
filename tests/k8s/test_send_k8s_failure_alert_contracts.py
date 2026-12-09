"""Ownership tests keeping failure-alert policy out of CLI orchestration."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from k8s.failure_logging import k8s_failure_alert_delivery
from k8s.failure_logging import k8s_failure_alert_notification
from k8s.failure_logging import k8s_failure_alert_state
from k8s.failure_logging import k8s_failure_alert_state_runtime
from k8s.failure_logging import send_k8s_failure_alert
from tests.support.k8s_failure_alert_test_support import set_required_smtp_env


def test_notification_policy_is_direct_without_command_exports() -> None:
    """Keep transition selection and message composition out of CLI orchestration."""

    assert k8s_failure_alert_notification.__all__ == [
        "AlertMessageContext",
        "build_message",
        "select_notification_kind",
        "status_reason",
    ]
    for name in k8s_failure_alert_notification.__all__:
        assert name not in send_k8s_failure_alert.__dict__
    command_source = Path(send_k8s_failure_alert.__file__).read_text(encoding="utf-8")
    notification_source = Path(k8s_failure_alert_notification.__file__).read_text(
        encoding="utf-8"
    )
    assert "k8s_failure_alert_notification import (" in command_source
    assert "build_message" not in command_source
    assert "EmailMessage" not in command_source
    delivery_source = Path(k8s_failure_alert_delivery.__file__).read_text(encoding="utf-8")
    assert "from k8s.failure_logging.k8s_failure_alert_notification import" in delivery_source
    assert "_build_message(context, notification_kind, smtp_settings)" in delivery_source
    assert "def build_message(" not in delivery_source
    for cli_dependency in ("argparse", "os.environ", "print("):
        assert cli_dependency not in notification_source
        assert cli_dependency not in delivery_source


def test_delivery_skip_reason_owns_every_non_delivering_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explain each suppressed transition once, and stay silent when delivery should run."""

    set_required_smtp_env(monkeypatch)
    failing = send_k8s_failure_alert.AlertTransition(
        resource_type="job",
        resource_name="demo-job",
        namespace="demo-ns",
    )
    recovered = replace(failing, status=k8s_failure_alert_state.STATUS_OK)
    skip_reason = send_k8s_failure_alert._delivery_skip_reason

    assert skip_reason(failing, previous="ok", notification_kind="failure") is None
    assert skip_reason(recovered, previous="ok", notification_kind="") is None

    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    assert skip_reason(failing, previous="ok", notification_kind="failure") == (
        "SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled."
    )
    monkeypatch.delenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED")
    monkeypatch.delenv("SMTP_HOST")
    assert skip_reason(failing, previous="ok", notification_kind="recovery") == (
        "SMTP alerting skipped; missing env: SMTP_HOST"
    )

    assert skip_reason(failing, previous="failing", notification_kind="") == (
        "Failure alert suppressed; job/demo-job is already failing."
    )
    assert skip_reason(recovered, previous="failing", notification_kind="") == (
        "Recovery alert skipped; SEND_RECOVERY_ALERTS is not enabled."
    )


def test_notification_kind_is_selected_from_explicit_transition_policy() -> None:
    """Select failure and optional recovery mail without reading process state."""

    select = k8s_failure_alert_notification.select_notification_kind

    assert select("failing", "", send_recovery_alerts=False) == "failure"
    assert select("failing", "failing", send_recovery_alerts=True) is None
    assert select("ok", "failing", send_recovery_alerts=False) is None
    assert select("ok", "failing", send_recovery_alerts=True) == "recovery"


def test_state_runtime_is_direct_without_command_exports() -> None:
    """Keep backend selection out of CLI orchestration."""

    assert k8s_failure_alert_state_runtime.__all__ == [
        "AlertStateStore",
        "load_transition_state",
    ]
    for name in k8s_failure_alert_state_runtime.__all__:
        assert name not in send_k8s_failure_alert.__dict__
    command_source = Path(send_k8s_failure_alert.__file__).read_text(encoding="utf-8")
    runtime_source = Path(k8s_failure_alert_state_runtime.__file__).read_text(encoding="utf-8")
    assert "load_transition_state as _load_transition_state" in command_source
    for state_dependency in (
        "KubernetesAnnotationStateStore",
        "load_state",
        "state_file_path",
        "write_state",
    ):
        assert state_dependency not in command_source
    for cli_dependency in ("argparse", "os.environ", "print("):
        assert cli_dependency not in runtime_source


def test_file_backend_returns_a_store_that_keeps_written_state(tmp_path: Path) -> None:
    """Give the file backend the same load and write interface as the annotation store."""

    path = tmp_path / "alerts.json"
    state, store = k8s_failure_alert_state_runtime.load_transition_state(
        backend="file",
        namespace="ihv-cenic",
        resource_type="cronjob",
        resource_name="example",
        explicit_file_path=str(path),
    )
    assert state == k8s_failure_alert_state.empty_state()

    state["resources"]["key"] = {"status": "failing"}
    store.write(state)

    assert store.load() == state
    assert store == k8s_failure_alert_state.FileAlertStateStore(path)


def test_unsupported_state_backend_is_rejected() -> None:
    """Reject a backend name that selects neither a file nor an annotation."""

    with pytest.raises(ValueError, match="Unsupported FAILURE_ALERT_STATE_BACKEND: redis"):
        k8s_failure_alert_state_runtime.load_transition_state(
            backend=" redis ",
            namespace="ihv-cenic",
            resource_type="cronjob",
            resource_name="example",
            explicit_file_path="",
        )


def test_file_state_write_keeps_shared_persistence_fail_soft(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    """Do not mask a wrapped command when the shared atomic state write fails."""

    def fail_write(_path: Path, _state: dict[str, object]) -> None:
        """Simulate an unavailable state destination."""

        raise OSError("read-only filesystem")

    monkeypatch.setattr(
        k8s_failure_alert_state,
        "_write_json_object_atomically",
        fail_write,
    )

    k8s_failure_alert_state.write_state(
        tmp_path / "alerts.json",
        k8s_failure_alert_state.empty_state(),
    )

    assert "could not write alert state" in capsys.readouterr().err
