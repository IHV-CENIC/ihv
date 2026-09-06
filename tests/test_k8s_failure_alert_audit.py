"""Protect durable audit recording for transition-based SMTP delivery."""

from __future__ import annotations

from email.message import EmailMessage
import json
from pathlib import Path
from typing import Any
import urllib.error

import pytest

from scripts import k8s_failure_alert_audit as audit
from scripts import k8s_failure_alert_smtp as smtp
from scripts import send_k8s_failure_alert as sender


def _audit_environment(**overrides: str) -> dict[str, str]:
    """Build the audit environment variables, with per-test overrides."""

    values = {
        "FAILURE_ALERT_AUDIT_URL": (
            "https://map.example.test/chirpstack-integration?event=alert_delivery"
        ),
        "FAILURE_ALERT_AUDIT_TOKEN": "audit-token",
        "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS": "4",
        "FAILURE_ALERT_AUDIT_ATTEMPTS": "2",
        "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS": "1",
    }
    values.update(overrides)
    return values


def _smtp_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the SMTP variables the alert sender requires."""

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_SECURITY", "none")
    monkeypatch.setenv("SMTP_FROM", "alerts@example.test")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.test")


def test_audit_settings_are_optional_as_a_pair_and_reject_partial_configuration() -> None:
    """Take the audit URL and token together, or neither, and reject one without the other."""

    assert audit.AlertDeliveryAuditSettings.from_environment({}) is None
    with pytest.raises(ValueError, match="FAILURE_ALERT_AUDIT_TOKEN"):
        audit.AlertDeliveryAuditSettings.from_environment(
            {"FAILURE_ALERT_AUDIT_URL": "https://audit.example.test"}
        )

    settings = audit.AlertDeliveryAuditSettings.from_environment(_audit_environment())

    assert settings is not None
    assert settings.timeout_seconds == 4
    assert settings.attempts == 2
    assert settings.retry_delay_seconds == 1


def test_audit_transport_retries_one_idempotent_json_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry the same audit record, which the delivery ID makes safe to repeat."""

    settings = audit.AlertDeliveryAuditSettings.from_environment(_audit_environment())
    assert settings is not None
    requests: list[Any] = []
    sleeps: list[int] = []

    class Response:
        status = 204

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def urlopen(request: Any, **kwargs: Any) -> Response:
        requests.append((request, kwargs))
        if len(requests) == 1:
            raise urllib.error.URLError("temporary audit outage")
        return Response()

    monkeypatch.setattr(audit.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(audit.time, "sleep", sleeps.append)
    record = {"deliveryId": "id-1", "deliveryStatus": "prepared"}

    audit.record_delivery(settings, record)

    assert sleeps == [1]
    assert len(requests) == 2
    request, kwargs = requests[-1]
    assert request.full_url.endswith("event=alert_delivery")
    assert request.headers["Authorization"] == "Bearer audit-token"
    assert json.loads(request.data) == record
    assert kwargs == {"timeout": 4}


def test_alert_sender_archives_prepared_and_smtp_accepted_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record the prepared alert before the send, and the accepted result after it."""

    _smtp_environment(monkeypatch)
    for name, value in _audit_environment().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_REQUIRED", "1")
    monkeypatch.setenv("FAILURE_ALERT_OBSERVED_AT", "2026-08-29T19:01:00Z")
    messages: list[EmailMessage] = []
    audit_records: list[dict[str, Any]] = []
    monkeypatch.setattr(smtp, "send_message", lambda message, _: messages.append(message))
    monkeypatch.setattr(
        audit,
        "record_delivery",
        lambda _settings, record: audit_records.append(dict(record)),
    )

    assert (
        sender.send_transition(
            sender.AlertTransition(
                resource_type="prometheus-alert",
                resource_name="IHVCronJobRunFailed[cronjob=demo]",
                namespace="nrp-thingsboard",
                reason="newest terminal Job failed",
                state_file=str(tmp_path / "state.json"),
            )
        )
        == 0
    )

    assert len(messages) == 1
    assert [record["deliveryStatus"] for record in audit_records] == [
        "prepared",
        "smtp-accepted",
    ]
    assert audit_records[0]["deliveryId"] == audit_records[1]["deliveryId"]
    assert messages[0]["Message-ID"] == audit_records[0]["messageId"]
    assert audit_records[1]["smtpAcceptedAt"]
    assert audit_records[1]["notificationKind"] == "failure"
    assert audit_records[1]["observedAt"] == "2026-08-29T19:01:00Z"
    assert "SMTP_PASSWORD" not in json.dumps(audit_records)
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert audit.AUDIT_OUTBOX_KEY not in state


def test_required_audit_configuration_blocks_smtp_before_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refuse to send mail when the audit is required but not configured."""

    _smtp_environment(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_REQUIRED", "1")
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_URL", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_TOKEN", raising=False)
    messages: list[EmailMessage] = []
    monkeypatch.setattr(smtp, "send_message", lambda message, _: messages.append(message))

    with pytest.raises(ValueError, match="FAILURE_ALERT_AUDIT_URL"):
        sender.send_transition(
            sender.AlertTransition(
                resource_type="job",
                resource_name="demo",
                namespace="demo",
                state_file=str(tmp_path / "state.json"),
            )
        )

    assert messages == []


def test_every_smtp_delivery_requires_audit_even_without_required_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Require an audit before every send, whatever the required flag says."""

    _smtp_environment(monkeypatch)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_REQUIRED", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_URL", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_TOKEN", raising=False)
    messages: list[EmailMessage] = []
    monkeypatch.setattr(smtp, "send_message", lambda message, _: messages.append(message))

    with pytest.raises(ValueError, match="required before SMTP delivery"):
        sender.send_transition(
            sender.AlertTransition(
                resource_type="job",
                resource_name="demo",
                namespace="demo",
                state_file=str(tmp_path / "state.json"),
            )
        )

    assert messages == []


def test_smtp_accepted_outbox_is_retried_without_resending_mail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry an accepted but unrecorded delivery without sending the mail again."""

    _smtp_environment(monkeypatch)
    for name, value in _audit_environment().items():
        monkeypatch.setenv(name, value)
    state_path = tmp_path / "state.json"
    record = {"deliveryId": "pending-id", "deliveryStatus": "smtp-accepted"}
    state = {"version": 1, "resources": {}}
    audit.enqueue_delivery(state, record)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    archived: list[dict[str, Any]] = []
    messages: list[EmailMessage] = []
    monkeypatch.setattr(
        audit,
        "record_delivery",
        lambda _settings, payload: archived.append(dict(payload)),
    )
    monkeypatch.setattr(smtp, "send_message", lambda message, _: messages.append(message))
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")

    assert (
        sender.send_transition(
            sender.AlertTransition(
                resource_type="job",
                resource_name="demo",
                namespace="demo",
                status="ok",
                state_file=str(state_path),
            )
        )
        == 0
    )

    assert archived == [record]
    assert messages == []
    persisted = json.loads(state_path.read_text(encoding="utf-8"))
    assert audit.AUDIT_OUTBOX_KEY not in persisted
