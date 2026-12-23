"""Deliver one alert digest through the audited email, Slack, and webhook path."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from k8s.alerting import smtp
from k8s.alerting import webhook
from k8s.alerting.notification import (
    AlertMessageContext,
    build_message,
)
from k8s.alerting.state import FileAlertStateStore, empty_state
from k8s.alerting.send_digest import AlertDigest, send_digest
from tests.support.alerting_test_support import set_required_smtp_env


TITLE = "Alert digest 07:00 PST: 2 warning alerts"
TEXT = "IHV warning alert digest\n" + "\n".join(f"{n}. IHVAlert{n}" for n in range(900))
DIGEST = AlertDigest(
    namespace="nrp-thingsboard",
    resource_type="prometheus-alert-digest",
    resource_name="warning-alerts",
    title=TITLE,
    text=TEXT,
)


def _context() -> AlertMessageContext:
    return AlertMessageContext(
        namespace="nrp-thingsboard",
        resource_type="prometheus-alert-digest",
        resource_name="warning-alerts",
        status="ok",
        reason=TITLE,
        exit_code="",
        details_file="",
        observed_at="2026-12-03T15:00:05Z",
        pod_name="digest-pod",
        subject_prefix="[IHV][Prometheus]",
        body=TEXT,
        severity="warning",
    )


def test_digest_message_keeps_its_full_text_and_own_subject() -> None:
    """Use the digest title as the subject and keep every line of a long body."""
    settings = smtp.SmtpSettings.from_env(
        {
            "SMTP_HOST": "smtp.example.test",
            "SMTP_PORT": "25",
            "SMTP_SECURITY": "none",
            "SMTP_FROM": "alerts@example.test",
            "ALERT_EMAIL_TO": "ops@example.test",
        }
    )
    message = build_message(_context(), "digest", settings)

    assert message["Subject"] == f"[WARNING][IHV][Prometheus] {TITLE}"
    body = message.get_content()
    assert len(TEXT) > 4000
    assert body.startswith(TEXT)
    assert "Pod: digest-pod" in body
    assert "failed" not in message["Subject"] and "recovered" not in message["Subject"]


class _Receiver:
    """Record webhook requests and answer with a configurable status."""

    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.status = 200
        self.next_statuses: list[int] = []
        self.delays: list[float] = []

    def open(self, request: Any, *, timeout: int) -> _Receiver:
        self.requests.append(request)
        if self.next_statuses:
            self.status = self.next_statuses.pop(0)
        return self

    def __enter__(self) -> _Receiver:
        return self

    def __exit__(self, *args: object) -> None:
        return None


@pytest.fixture
def receiver(monkeypatch) -> _Receiver:
    result = _Receiver()
    monkeypatch.setattr(webhook.urllib.request, "build_opener", lambda *args: result)
    monkeypatch.setattr(webhook.time, "sleep", result.delays.append)
    return result


def test_digest_webhooks_post_plain_text_once_per_channel(receiver, monkeypatch) -> None:
    """Split long Slack text into plain blocks and keep the bearer token off Slack."""
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_URL", "https://receiver.example.test/alerts")
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_TOKEN", "secret-token")

    webhook.notify_digest_webhooks(_context())

    by_url = {request.full_url: request for request in receiver.requests}
    assert len(receiver.requests) == 2
    slack = by_url["https://hooks.slack.com/services/test"]
    payload = json.loads(slack.data)
    assert payload["text"] == f"[WARNING][IHV][Prometheus] {TITLE}\n\n{TEXT}"
    assert payload["mrkdwn"] is False
    assert all(block["text"]["type"] == "plain_text" for block in payload["blocks"])
    assert all(len(block["text"]["text"]) <= 3000 for block in payload["blocks"])
    assert "".join(b["text"]["text"] for b in payload["blocks"]).replace("\n", "") == (
        payload["text"].replace("\n", "")
    )
    assert slack.get_header("Authorization") is None
    generic = json.loads(by_url["https://receiver.example.test/alerts"].data)
    assert generic["notification_kind"] == "digest"
    assert generic["text"] == TEXT and generic["reason"] == TITLE
    assert by_url["https://receiver.example.test/alerts"].get_header("Authorization") == (
        "Bearer secret-token"
    )


def test_digest_webhook_posts_again_after_a_rejected_post(
    receiver, monkeypatch, capsys
) -> None:
    """Retry a rejected Slack post, and print no warning when a later attempt succeeds."""
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL", raising=False)
    receiver.next_statuses = [500, 503, 200]

    webhook.notify_digest_webhooks(_context())

    assert len(receiver.requests) == 3
    assert receiver.delays == [5, 5]
    assert "WARNING" not in capsys.readouterr().err


def test_digest_webhook_warns_once_after_the_last_attempt(
    receiver, monkeypatch, capsys
) -> None:
    """Stop after the configured attempts and print one warning for the channel."""
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_ATTEMPTS", "2")
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_RETRY_DELAY_SECONDS", "1")
    receiver.status = 500

    webhook.notify_digest_webhooks(_context())

    assert len(receiver.requests) == 2
    assert receiver.delays == [1]
    assert capsys.readouterr().err.count("WARNING: webhook delivery failed") == 1


def test_digest_webhook_does_not_retry_an_invalid_endpoint(
    receiver, monkeypatch, capsys
) -> None:
    """Warn at once about a configuration error, because another attempt cannot pass."""
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "http://hooks.slack.com/services/test")
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL", raising=False)

    webhook.notify_digest_webhooks(_context())

    assert receiver.requests == [] and receiver.delays == []
    assert capsys.readouterr().err.count("WARNING: webhook delivery failed") == 1


@pytest.fixture
def delivery(monkeypatch, tmp_path: Path, receiver) -> dict[str, Any]:
    """Configure audited SMTP and Slack with recording fakes."""
    set_required_smtp_env(monkeypatch)
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "1")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL", raising=False)
    sent: list[Any] = []
    monkeypatch.setattr(smtp, "send_message", lambda message, settings: sent.append(message))
    return {"sent": sent, "path": tmp_path / "state.json", "receiver": receiver}


def _record(state: dict[str, Any]) -> None:
    state["digest_window"] = {"covered_until": "2026-12-03T15:00:00+00:00"}


def _saved(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_send_digest_emails_first_then_posts_to_slack(delivery) -> None:
    """Persist the caller's window record with the accepted email."""
    state = empty_state()
    send_digest(
        DIGEST, state=state, state_owner=FileAlertStateStore(delivery["path"]), record=_record
    )

    assert [m["Subject"] for m in delivery["sent"]] == [
        f"[WARNING][IHV][{DIGEST.namespace}] {TITLE}"
    ]
    assert len(delivery["receiver"].requests) == 1
    saved = _saved(delivery["path"])
    assert saved["digest_window"] == {"covered_until": "2026-12-03T15:00:00+00:00"}
    record = saved["resources"][
        '["nrp-thingsboard","prometheus-alert-digest","warning-alerts"]'
    ]
    assert record["last_reason"] == TITLE


def test_each_digest_of_one_identity_continues_one_email_thread(delivery) -> None:
    """Stack warning digests in one conversation, whatever their age."""
    store = FileAlertStateStore(delivery["path"])
    send_digest(DIGEST, state=store.load(), state_owner=store, record=_record)
    state = store.load()
    key = '["nrp-thingsboard","prometheus-alert-digest","warning-alerts"]'
    state["resources"][key]["status_since"] = "2026-01-01T00:00:00+00:00"
    store.write(state)
    send_digest(DIGEST, state=store.load(), state_owner=store, record=_record)

    first, second = delivery["sent"]
    assert (
        first["Subject"] == second["Subject"] == f"[WARNING][IHV][{DIGEST.namespace}] {TITLE}"
    )
    assert first["In-Reply-To"] is None
    assert second["In-Reply-To"] == second["References"] == first["Message-ID"]
    assert _saved(delivery["path"])["resources"][key]["thread"]["last"] == str(
        second["Message-ID"]
    )


def test_disabled_email_still_records_the_window(delivery, monkeypatch, capsys) -> None:
    """Skip SMTP when notifications are off, and still keep the window record."""
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    state = empty_state()
    send_digest(
        DIGEST, state=state, state_owner=FileAlertStateStore(delivery["path"]), record=_record
    )

    assert delivery["sent"] == []
    assert "FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled" in capsys.readouterr().err
    assert _saved(delivery["path"])["digest_window"]["covered_until"]
    assert len(delivery["receiver"].requests) == 1


def test_missing_audit_transport_blocks_the_digest_email(delivery, monkeypatch) -> None:
    """Refuse SMTP without the audit archive and keep the window unrecorded."""
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_URL")
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_TOKEN")
    with pytest.raises(ValueError, match="FAILURE_ALERT_AUDIT_URL"):
        send_digest(
            DIGEST,
            state=empty_state(),
            state_owner=FileAlertStateStore(delivery["path"]),
            record=_record,
        )
    assert delivery["sent"] == [] and delivery["receiver"].requests == []
    assert "digest_window" not in _saved(delivery["path"])


def test_failed_slack_post_keeps_the_accepted_email(delivery, capsys) -> None:
    """Warn about a rejected Slack post without failing an accepted digest."""
    delivery["receiver"].status = 500
    send_digest(
        DIGEST,
        state=empty_state(),
        state_owner=FileAlertStateStore(delivery["path"]),
        record=_record,
    )

    assert len(delivery["sent"]) == 1
    assert len(delivery["receiver"].requests) == 3
    assert "WARNING: webhook delivery" in capsys.readouterr().err
    assert _saved(delivery["path"])["digest_window"]
