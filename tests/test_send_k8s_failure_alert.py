"""Regression tests for the shared Kubernetes failure alert helper."""

from __future__ import annotations

from dataclasses import replace
import json
import os
import subprocess
import sys
from email.message import EmailMessage
from importlib.util import find_spec
from pathlib import Path

import pytest
import yaml

from scripts import k8s_failure_alert_delivery
from scripts import k8s_failure_alert_notification
from scripts import k8s_failure_alert_smtp
from scripts import k8s_failure_alert_state
from scripts import k8s_failure_alert_state_runtime
from scripts import send_k8s_failure_alert
from tests.k8s_failure_alert_test_support import RecordingAlertStateStoreFactory


REPO_ROOT = Path(__file__).resolve().parents[1]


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


def test_delivery_validation_pair_isolates_state_and_restores_environment(
    monkeypatch: pytest.MonkeyPatch,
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
        return 3 if transition.status == "failing" else 7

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
        failure_details={"ok": False},
        recovery_details={"ok": True},
    )

    assert result == 7
    assert [transition.status for transition in calls] == ["failing", "ok"]
    assert calls[0].state_file == calls[1].state_file
    assert calls[0].state_file
    assert not Path(calls[0].state_file).parent.exists()
    assert details == [{"ok": False}, {"ok": True}]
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
        "main",
        "send_delivery_validation_pair",
        "send_transition",
        "send_transition_with_json_details",
    ]
    for relative_path in (
        "dashboard/chirpstack/local_archive/watchdog.py",
        "scripts/chirpstack_archive_deadman.py",
        "scripts/external_cluster_monitor.py",
        "scripts/prometheus_alert_email_bridge.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "AlertTransition(" in source
        assert "send_k8s_failure_alert.main(" not in source
        assert "from scripts.send_k8s_failure_alert import main" not in source

    for relative_path in (
        "dashboard/chirpstack/local_archive/watchdog.py",
        "scripts/external_cluster_monitor.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _configure_alert_environment" not in source
        assert "NamedTemporaryFile" not in source
        assert "configure_file_alert_environment" in source
        assert "send_delivery_validation_pair" in source
        assert "send_transition_with_json_details" in source

    deadman_source = (REPO_ROOT / "scripts/chirpstack_archive_deadman.py").read_text(
        encoding="utf-8"
    )
    assert "tempfile" not in deadman_source
    assert "send_transition_with_json_details" in deadman_source

    prometheus_source = (REPO_ROOT / "scripts/prometheus_alert_email_bridge.py").read_text(
        encoding="utf-8"
    )
    assert "_write_alert_details" not in prometheus_source
    assert "ihv-prometheus-alerts-" not in prometheus_source
    assert "send_delivery_validation_pair" in prometheus_source
    assert "send_transition_with_json_details" in prometheus_source

    for relative_path in (
        "dashboard/chirpstack/local_archive/watchdog.py",
        "scripts/external_cluster_monitor.py",
        "scripts/prometheus_alert_email_bridge.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _parse_args" not in source
        assert "delivery_validation_requested" in source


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
        "persist_k8s_failure_logs.py": "from scripts.k8s_failure_capture import",
        "k8s_failure_alert_notification.py": "class AlertMessageContext:",
        "k8s_failure_alert_smtp.py": "class SmtpSettings:",
        "k8s_failure_alert_state_runtime.py": "def load_transition_state(",
        "k8s_failure_alert_state.py": "from scripts.json_helpers import (",
        "prometheus_alert_contract.py": "def firing_alerts(",
        "prometheus_alert_email_bridge.py": "def run_bridge(",
        "send_k8s_failure_alert.py": "from scripts.k8s_failure_alert_state import",
        "k8s_failure_alert_state_kubernetes.py": (
            "from scripts.k8s_failure_alert_state import empty_state"
        ),
    }

    assert find_spec("send_k8s_failure_alert") is None
    for module_name, expected_import in package_imports.items():
        source = (REPO_ROOT / "scripts" / module_name).read_text(encoding="utf-8")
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
    assert "scripts.send_k8s_failure_alert" in configmap_manifest
    assert "from k8s_failure_alert_state import" not in configmap_manifest
    assert "from k8s_failure_capture import" not in configmap_manifest
    assert "from failure_log_upload import" not in configmap_manifest


def test_failure_logging_configmap_matches_every_declared_asset() -> None:
    """Keep the generated runtime byte-aligned with its direct source owners."""

    asset_owner = REPO_ROOT / "scripts" / "failure_logging_asset_paths.sh"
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
    assert "from scripts.k8s_failure_alert_notification import" in delivery_source
    assert "_build_message(context, notification_kind, smtp_settings)" in delivery_source
    assert "def build_message(" not in delivery_source
    for cli_dependency in ("argparse", "os.environ", "print("):
        assert cli_dependency not in notification_source
        assert cli_dependency not in delivery_source


def test_delivery_skip_reason_owns_every_non_delivering_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explain each suppressed transition once, and stay silent when delivery should run."""

    _set_required_smtp_env(monkeypatch)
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
    """Keep backend selection and persistence dispatch out of CLI orchestration."""

    assert k8s_failure_alert_state_runtime.__all__ == [
        "StateOwner",
        "load_transition_state",
        "persist_transition_state",
    ]
    for name in k8s_failure_alert_state_runtime.__all__:
        assert name not in send_k8s_failure_alert.__dict__
    command_source = Path(send_k8s_failure_alert.__file__).read_text(encoding="utf-8")
    runtime_source = Path(k8s_failure_alert_state_runtime.__file__).read_text(encoding="utf-8")
    assert "load_transition_state as _load_transition_state" in command_source
    assert "persist_transition_state as _persist_transition_state" in command_source
    for state_dependency in (
        "KubernetesAnnotationStateStore",
        "load_state",
        "state_file_path",
        "write_state",
    ):
        assert state_dependency not in command_source
    for cli_dependency in ("argparse", "os.environ", "print("):
        assert cli_dependency not in runtime_source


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


def _set_required_smtp_env(monkeypatch) -> None:
    """Populate the minimum audited SMTP environment required by the alert helper."""

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_SECURITY", "none")
    monkeypatch.setenv("SMTP_FROM", "alerts@example.test")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.test")
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_URL", "https://audit.example.test/events")
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_TOKEN", "audit-token")
    monkeypatch.setattr(
        send_k8s_failure_alert._audit,
        "record_delivery",
        lambda _settings, _record: None,
    )
    monkeypatch.delenv("SEND_RECOVERY_ALERTS", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", raising=False)
    monkeypatch.delenv("ALERT_EMAIL_SUBJECT_PREFIX", raising=False)


def test_alert_helper_skips_when_smtp_env_is_missing(tmp_path: Path) -> None:
    """Missing SMTP configuration should not mask the wrapped job failure path."""

    state_file = tmp_path / "alert-state.json"
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("SMTP_")
        and key not in {"ALERT_EMAIL_TO", "FAILURE_ALERT_NOTIFICATIONS_ENABLED"}
    }

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.send_k8s_failure_alert",
            "job",
            "demo-job",
            "demo-ns",
            "--reason",
            "demo failed",
            "--exit-code",
            "7",
            "--state-file",
            str(state_file),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert "SMTP alerting skipped; missing env:" in proc.stderr


def test_alert_helper_suppresses_repeated_failure_until_ok_transition(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    """Send only on OK-to-failing transitions and reset state after a success."""

    state_file = tmp_path / "alert-state.json"
    sent_messages: list[EmailMessage] = []
    _set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_OBSERVED_AT", "2026-07-02T12:53:57Z")
    monkeypatch.setattr(
        k8s_failure_alert_smtp,
        "send_message",
        lambda message, _: sent_messages.append(message),
    )

    failure_argv = [
        "job",
        "demo-job",
        "demo-ns",
        "--reason",
        "demo failed",
        "--exit-code",
        "7",
        "--state-file",
        str(state_file),
    ]
    ok_argv = [
        "job",
        "demo-job",
        "demo-ns",
        "--reason",
        "wrapped command succeeded",
        "--status",
        "ok",
        "--state-file",
        str(state_file),
    ]

    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert len(sent_messages) == 1
    assert sent_messages[0]["Subject"] == "[demo-ns] job/demo-job failed exit 7"
    assert "Observed at: 2026-07-02T12:53:57Z" in sent_messages[0].get_content()

    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert len(sent_messages) == 1
    assert "already failing" in capsys.readouterr().err

    assert send_k8s_failure_alert.main(ok_argv) == 0
    assert len(sent_messages) == 1
    state = json.loads(state_file.read_text(encoding="utf-8"))
    record = next(iter(state["resources"].values()))
    assert record["status"] == "ok"

    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert len(sent_messages) == 2


def test_alert_helper_updates_state_while_legacy_notifications_are_disabled(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    state_file = tmp_path / "alert-state.json"
    sent_messages: list[EmailMessage] = []
    _set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    monkeypatch.setattr(
        k8s_failure_alert_smtp,
        "send_message",
        lambda message, _: sent_messages.append(message),
    )

    assert (
        send_k8s_failure_alert.main(
            ["job", "demo-job", "demo-ns", "--state-file", str(state_file)]
        )
        == 0
    )

    assert sent_messages == []
    assert "FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled" in capsys.readouterr().err
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert next(iter(state["resources"].values()))["status"] == "failing"


def test_alert_helper_persists_transitions_through_kubernetes_annotation(
    monkeypatch,
    capsys,
) -> None:
    """Deduplicate separate helper invocations through one stable Kubernetes owner."""

    store_factory = RecordingAlertStateStoreFactory()
    sent_messages: list[EmailMessage] = []
    _set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "kubernetes-annotation")

    monkeypatch.setattr(
        k8s_failure_alert_state_runtime.KubernetesAnnotationStateStore,
        "from_environment",
        staticmethod(store_factory),
    )
    monkeypatch.setattr(
        k8s_failure_alert_smtp,
        "send_message",
        lambda message, _: sent_messages.append(message),
    )
    failure_argv = [
        "cronjob",
        "map-dagster-run-pod-health",
        "ihv-cenic",
        "--reason",
        "one run pod is unschedulable",
        "--exit-code",
        "1",
    ]
    ok_argv = [
        "cronjob",
        "map-dagster-run-pod-health",
        "ihv-cenic",
        "--status",
        "ok",
    ]

    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert len(sent_messages) == 1
    assert "already failing" in capsys.readouterr().err

    assert send_k8s_failure_alert.main(ok_argv) == 0
    assert send_k8s_failure_alert.main(failure_argv) == 0
    assert len(sent_messages) == 2
    assert (
        store_factory.requests
        == [
            {
                "namespace": "ihv-cenic",
                "resource_type": "cronjob",
                "resource_name": "map-dagster-run-pod-health",
            }
        ]
        * 4
    )


def test_alert_helper_can_separate_alert_identity_from_annotation_owner(
    monkeypatch,
) -> None:
    """Store many logical alerts on one stable CronJob annotation."""

    store_factory = RecordingAlertStateStoreFactory()
    sent_messages: list[EmailMessage] = []
    _set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "kubernetes-annotation")

    monkeypatch.setattr(
        k8s_failure_alert_state_runtime.KubernetesAnnotationStateStore,
        "from_environment",
        staticmethod(store_factory),
    )
    monkeypatch.setattr(
        k8s_failure_alert_smtp,
        "send_message",
        lambda message, _: sent_messages.append(message),
    )

    owner_args = [
        "--state-owner-namespace",
        "nrp-thingsboard",
        "--state-owner-resource-type",
        "cronjob",
        "--state-owner-resource-name",
        "ihv-prometheus-alert-email",
    ]
    for alert_name in ("memory-warning[pod=a]", "query-errors[service=influx]"):
        assert (
            send_k8s_failure_alert.main(
                [
                    "prometheus-alert",
                    alert_name,
                    "nrp-thingsboard",
                    *owner_args,
                ]
            )
            == 0
        )

    assert len(sent_messages) == 2
    assert len(store_factory.store.state["resources"]) == 2
    assert store_factory.requests == [
        {
            "namespace": "nrp-thingsboard",
            "resource_type": "cronjob",
            "resource_name": "ihv-prometheus-alert-email",
        },
        {
            "namespace": "nrp-thingsboard",
            "resource_type": "cronjob",
            "resource_name": "ihv-prometheus-alert-email",
        },
    ]


def test_alert_helper_sends_recovery_when_enabled(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Optionally send a recovery message on a failing-to-OK transition."""

    state_file = tmp_path / "alert-state.json"
    sent_messages: list[EmailMessage] = []
    _set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "1")
    monkeypatch.setattr(
        k8s_failure_alert_smtp,
        "send_message",
        lambda message, _: sent_messages.append(message),
    )

    assert (
        send_k8s_failure_alert.main(
            [
                "job",
                "demo-job",
                "demo-ns",
                "--exit-code",
                "7",
                "--state-file",
                str(state_file),
            ]
        )
        == 0
    )
    assert (
        send_k8s_failure_alert.main(
            [
                "job",
                "demo-job",
                "demo-ns",
                "--status",
                "ok",
                "--state-file",
                str(state_file),
            ]
        )
        == 0
    )

    assert len(sent_messages) == 2
    assert sent_messages[1]["Subject"] == "[demo-ns] job/demo-job recovered"
    assert "Status: ok" in sent_messages[1].get_content()
