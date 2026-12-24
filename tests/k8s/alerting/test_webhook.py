"""Protect webhook isolation, retries, and credential handling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from k8s.alerting import webhook
from k8s.alerting.send_failure_alert import AlertTransition, send_transition


class Receiver:
    """Capture requests and simulate receiver acceptance or failure."""

    status = 204

    def __init__(self) -> None:
        """Start with an empty request log and an available receiver."""
        self.requests: list[Any] = []
        self.fail = False

    def open(self, request: Any, *, timeout: int) -> Receiver:
        """Record the bounded request, then apply the selected transport result."""
        assert timeout == 5
        self.requests.append(request)
        if self.fail:
            raise OSError("https://secret-token.example.test")
        return self

    def __enter__(self) -> Receiver:
        return self

    def __exit__(self, *args: object) -> None:
        pass


@pytest.fixture
def receiver(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Receiver:
    """Configure an isolated webhook channel without SMTP settings."""
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_URL", "https://receiver.example.test/alerts")
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_TOKEN", "secret-token")
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "file")
    monkeypatch.setenv("FAILURE_ALERT_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_URL", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_TOKEN", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_AUDIT_REQUIRED", raising=False)
    result = Receiver()
    monkeypatch.setattr(webhook.urllib.request, "build_opener", lambda *args: result)
    return result


def test_webhook_works_without_smtp_and_deduplicates(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Send failure and recovery once each while SMTP is disabled."""
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "1")
    failure = AlertTransition("cronjob", "example", "test")
    recovery = AlertTransition("cronjob", "example", "test", status="ok")
    for transition in (failure, failure, recovery, recovery, failure):
        assert send_transition(transition) == 0
    assert [json.loads(r.data)["notification_kind"] for r in receiver.requests] == [
        "failure",
        "recovery",
        "failure",
    ]
    assert receiver.requests[0].get_header("Authorization") == "Bearer secret-token"
    assert "details_file" not in json.loads(receiver.requests[0].data)


def test_failed_webhook_retries_without_resetting_smtp_state(
    receiver: Receiver, capsys: pytest.CaptureFixture[str]
) -> None:
    """Retry webhook delivery even when the shared SMTP state is already failing."""
    transition = AlertTransition("cronjob", "example", "test")
    receiver.fail = True
    assert send_transition(transition) == 0
    assert "secret-token" not in capsys.readouterr().err
    receiver.fail = False
    assert send_transition(transition) == 0
    assert send_transition(transition) == 0
    assert len(receiver.requests) == 2


@pytest.mark.parametrize(
    "url",
    [
        "http://receiver.test",
        "https://user:secret@receiver.test",
        "https://receiver.test/#secret",
    ],
)
def test_invalid_endpoint_never_receives_credentials(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    """Reject plaintext, embedded credentials, and URL fragments before transport."""
    monkeypatch.setenv("FAILURE_ALERT_WEBHOOK_URL", url)
    send_transition(AlertTransition("cronjob", "example", "test"))
    assert receiver.requests == []


def test_non_success_response_retries(receiver: Receiver) -> None:
    """Do not acknowledge a rejected webhook notification."""
    receiver.status = 503
    transition = AlertTransition("job", "example", "test")
    send_transition(transition)
    receiver.status = 204
    send_transition(transition)
    assert len(receiver.requests) == 2


def test_redirect_handler_rejects_redirects() -> None:
    """Keep authorization headers from reaching a redirected endpoint."""
    assert (
        webhook._NoRedirect().redirect_request(
            None, None, 302, "", {}, "https://elsewhere.test"
        )
        is None
    )


def test_slack_payload_and_independent_transitions(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Slack accepts plain text without inheriting generic bearer credentials."""
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "1")
    failure = AlertTransition("cronjob", "example", "test", reason="<@U123> & failure")
    send_transition(failure)
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    send_transition(failure)
    send_transition(failure)
    send_transition(AlertTransition("cronjob", "example", "test", status="ok"))
    requests = [
        r for r in receiver.requests if r.full_url.startswith("https://hooks.slack.com/")
    ]
    assert len(requests) == 2
    payloads = [json.loads(r.data) for r in requests]
    assert "Failed: CronJob - Example" in payloads[0]["text"]
    assert "Recovered: CronJob - Example" in payloads[1]["text"]
    blocks = payloads[0]["blocks"]
    assert "`test/cronjob/example`" in blocks[1]["elements"][0]["text"]
    assert blocks[2]["text"] == {
        "type": "plain_text",
        "text": "<@U123> & failure",
        "emoji": False,
    }
    assert payloads[0]["mrkdwn"] is False
    assert all(r.get_header("Authorization") is None for r in requests)
    assert "channel" not in payloads[0]


def test_slack_retries_failed_delivery(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rejected Slack message remains eligible for delivery."""
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    transition = AlertTransition("job", "example", "test")
    receiver.status = 429
    send_transition(transition)
    receiver.status = 200
    send_transition(transition)
    send_transition(transition)
    assert len(receiver.requests) == 2
