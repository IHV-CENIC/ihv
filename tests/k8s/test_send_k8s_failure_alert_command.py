"""End-to-end tests for the failure-alert command and its state backends."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from email.message import EmailMessage
from pathlib import Path

from k8s.failure_logging import k8s_failure_alert_smtp
from k8s.failure_logging import k8s_failure_alert_state_runtime
from k8s.failure_logging import send_k8s_failure_alert
from tests.support.k8s_failure_alert_test_support import (
    RecordingAlertStateStoreFactory,
    set_required_smtp_env,
)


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
            "k8s.failure_logging.send_k8s_failure_alert",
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
    set_required_smtp_env(monkeypatch)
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
    """Keep the alert state current while notifications are off, and send no mail."""

    state_file = tmp_path / "alert-state.json"
    sent_messages: list[EmailMessage] = []
    set_required_smtp_env(monkeypatch)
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
    set_required_smtp_env(monkeypatch)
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
    set_required_smtp_env(monkeypatch)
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
    set_required_smtp_env(monkeypatch)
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
