"""Mirror the email threads of each alert as Slack threads through the Slack Web API.

The fake Slack answers ``chat.postMessage`` with a new ``ts`` and the channel ID, as Slack
does also for a post to a ``#name``. It answers the reaction methods with ``ok``, or with a
set error.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.alerting import webhook
from k8s.alerting.notification import AlertMessageContext
from k8s.alerting.send_failure_alert import AlertTransition, send_transition
from k8s.alerting.state import FileAlertStateStore


TOKEN = "xoxb-test-token"
FAILURE = AlertTransition("cronjob", "example", "test")
RECOVERY = AlertTransition("cronjob", "example", "test", status="ok")
SLACK_KEY = '["test","cronjob","example"]'


class _Response:
    """One HTTP answer with a JSON body."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status = status
        self._body = json.dumps(body).encode()

    def read(self) -> bytes:
        """Return the JSON body."""
        return self._body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        pass


class SlackApi:
    """Answer Slack Web API requests: posts with a new ts, reactions with ok or an error."""

    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.error = ""
        self.reaction_errors: dict[str, str] = {}
        self.posts = 0

    def open(self, request: Any, *, timeout: int) -> _Response:
        """Record the request and answer it, or answer with the set error."""
        self.requests.append(request)
        if request.full_url != webhook.SLACK_API_URL:
            method = request.full_url.removeprefix(webhook.SLACK_API_BASE)
            if method in self.reaction_errors:
                return _Response(200, {"ok": False, "error": self.reaction_errors[method]})
            return _Response(200, {"ok": True})
        if self.error:
            return _Response(200, {"ok": False, "error": self.error})
        self.posts += 1
        return _Response(
            200, {"ok": True, "ts": f"1700000000.{self.posts:06d}", "channel": "C0TEST"}
        )

    @property
    def payloads(self) -> list[dict[str, Any]]:
        """Return the JSON body of each chat.postMessage request, in order."""
        return [
            json.loads(request.data)
            for request in self.requests
            if request.full_url == webhook.SLACK_API_URL
        ]

    @property
    def marks(self) -> list[tuple[str, dict[str, Any]]]:
        """Return the method and JSON body of each reaction request, in order."""
        return [
            (request.full_url.removeprefix(webhook.SLACK_API_BASE), json.loads(request.data))
            for request in self.requests
            if request.full_url != webhook.SLACK_API_URL
        ]


@pytest.fixture
def slack(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SlackApi:
    """Configure the Slack bot token and channel, with email and the generic webhook off."""
    monkeypatch.setenv("SLACK_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("SLACK_ALERT_CHANNEL", "C0TEST")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test")
    monkeypatch.delenv("FAILURE_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "1")
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "file")
    monkeypatch.setenv("FAILURE_ALERT_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "0")
    for name in ("FAILURE_ALERT_AUDIT_URL", "FAILURE_ALERT_AUDIT_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    api = SlackApi()
    monkeypatch.setattr(webhook.urllib.request, "build_opener", lambda *args: api)
    return api


def _state(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))


def test_a_bot_token_posts_each_incident_as_one_slack_thread(
    slack: SlackApi, tmp_path: Path
) -> None:
    """Start a thread with the failure and reply to it with the recovery and a re-fire."""
    for transition in (FAILURE, FAILURE, RECOVERY, FAILURE):
        assert send_transition(transition) == 0

    assert len(slack.payloads) == 3
    assert {r.get_header("Authorization") for r in slack.requests} == {f"Bearer {TOKEN}"}
    first, recovery, refire = slack.payloads
    assert first["channel"] == "C0TEST"
    assert "thread_ts" not in first and "reply_broadcast" not in first
    assert first["text"].splitlines() == [
        "[CRITICAL][IHV][test] CronJob - Example",
        "Failed: CronJob - Example",
    ]
    assert recovery["text"].splitlines() == [
        "[CRITICAL][IHV][test] CronJob - Example",
        "Recovered: CronJob - Example",
    ]
    assert [first["blocks"][0]["type"], recovery["blocks"][0]["type"]] == ["header", "section"]
    assert (recovery["thread_ts"], recovery["reply_broadcast"]) == ("1700000000.000001", False)
    assert (refire["thread_ts"], refire["reply_broadcast"]) == ("1700000000.000001", True)
    record = _state(tmp_path)["slack"]["resources"][SLACK_KEY]
    assert (record["status"], record["thread"]) == ("failing", {"ts": "1700000000.000001"})


def test_a_slack_failure_after_the_reopen_window_starts_a_new_thread(
    slack: SlackApi, tmp_path: Path
) -> None:
    """Give a new incident its own Slack thread, as it gets its own email subject."""
    send_transition(FAILURE)
    send_transition(RECOVERY)
    state = _state(tmp_path)
    state["slack"]["resources"][SLACK_KEY]["status_since"] = "2026-01-01T00:00:00+00:00"
    (tmp_path / "state.json").write_text(json.dumps(state), encoding="utf-8")
    send_transition(FAILURE)

    assert "thread_ts" not in slack.payloads[-1]
    record = _state(tmp_path)["slack"]["resources"][SLACK_KEY]
    assert record["thread"] == {"ts": "1700000000.000003"}


def test_a_rejected_slack_post_names_the_error_and_is_sent_again(
    slack: SlackApi, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep the prior Slack status, so the next observation sends the failure again."""
    slack.error = "not_in_channel"
    send_transition(FAILURE)
    err = capsys.readouterr().err
    assert "Slack API error not_in_channel" in err and TOKEN not in err
    assert SLACK_KEY not in _state(tmp_path).get("slack", {}).get("resources", {})

    slack.error = ""
    send_transition(FAILURE)
    assert len(slack.requests) == 2 and "thread_ts" not in slack.payloads[-1]


def test_a_blank_webhook_url_keeps_slack_off_with_a_bot_token(
    slack: SlackApi, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Keep the webhook URL as the Slack switch, so a probe that blanks it stays silent."""
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "")
    send_transition(FAILURE)
    store = FileAlertStateStore(tmp_path / "digest-state.json")
    webhook.notify_digest_webhooks(_digest_context(), state=store.load(), state_owner=store)

    assert slack.requests == []


def test_a_bot_token_without_a_channel_posts_nothing(
    slack: SlackApi, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse the Web API without a channel, and do not fall back to the webhook."""
    monkeypatch.delenv("SLACK_ALERT_CHANNEL")
    send_transition(FAILURE)

    assert slack.requests == []
    assert "SLACK_ALERT_CHANNEL" in capsys.readouterr().err


def _digest_context() -> AlertMessageContext:
    return AlertMessageContext(
        namespace="nrp-thingsboard",
        resource_type="prometheus-alert-digest",
        resource_name="warning-alerts",
        status="ok",
        reason="Alert Digest",
        exit_code="",
        details_file="",
        observed_at="2026-12-03T15:00:05Z",
        pod_name="digest-pod",
        subject_prefix="[IHV][Prometheus]",
        body="Alert digest 07:00 PST: 2 warning alerts",
        severity="warning",
    )


def test_each_digest_continues_one_slack_thread(slack: SlackApi, tmp_path: Path) -> None:
    """Stack warning digests in one Slack thread, as they stack in one email thread."""
    context = _digest_context()
    store = FileAlertStateStore(tmp_path / "digest-state.json")
    for _ in range(2):
        state = store.load()
        webhook.notify_digest_webhooks(context, state=state, state_owner=store)

    first, second = slack.payloads
    assert "thread_ts" not in first
    assert (second["thread_ts"], second["reply_broadcast"]) == ("1700000000.000001", True)
    assert second["text"].startswith("[WARNING][IHV][Prometheus] Alert Digest\n\n")


def test_a_digest_without_a_slack_channel_posts_nothing(
    slack: SlackApi,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Name the missing channel once, and leave the digest state unchanged."""
    monkeypatch.delenv("SLACK_ALERT_CHANNEL")
    store = FileAlertStateStore(tmp_path / "digest-state.json")
    state = store.load()
    webhook.notify_digest_webhooks(_digest_context(), state=state, state_owner=store)

    assert slack.requests == [] and "slack" not in state
    assert capsys.readouterr().err.count("SLACK_ALERT_CHANNEL") == 1


MARK = {"channel": "C0TEST", "timestamp": "1700000000.000001", "name": "white_check_mark"}


def test_a_recovery_marks_the_first_post_and_a_refire_removes_the_mark(
    slack: SlackApi,
) -> None:
    """Show a done alert in the channel view, and show it again as open when it fires."""
    for transition in (FAILURE, FAILURE, RECOVERY, FAILURE):
        send_transition(transition)

    assert slack.marks == [("reactions.add", MARK), ("reactions.remove", MARK)]


def test_the_mark_uses_the_channel_id_from_the_answer_of_slack(
    slack: SlackApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mark the thread also when the Secret names the channel as ``#name``."""
    monkeypatch.setenv("SLACK_ALERT_CHANNEL", "#ihv-alerts")
    send_transition(FAILURE)
    send_transition(RECOVERY)

    assert slack.payloads[0]["channel"] == "#ihv-alerts"
    assert slack.marks == [("reactions.add", MARK)]


def test_a_failed_mark_warns_once_and_keeps_the_recovery_state(
    slack: SlackApi, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep a missing reactions:write scope from sending the recovery again."""
    send_transition(FAILURE)
    slack.reaction_errors = {"reactions.add": "missing_scope"}
    send_transition(RECOVERY)
    send_transition(RECOVERY)

    err = capsys.readouterr().err
    assert err.count("WARNING") == 1 and "Slack API error missing_scope" in err
    assert TOKEN not in err and "C0TEST" not in err
    assert len(slack.payloads) == 2
    assert _state(tmp_path)["slack"]["resources"][SLACK_KEY]["status"] == "ok"


def test_a_mark_that_is_already_set_or_gone_is_no_error(
    slack: SlackApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """Accept the answer of a mark that a person already set or removed by hand."""
    slack.reaction_errors = {
        "reactions.add": "already_reacted",
        "reactions.remove": "no_reaction",
    }
    for transition in (FAILURE, RECOVERY, FAILURE):
        send_transition(transition)

    assert len(slack.marks) == 2 and "WARNING" not in capsys.readouterr().err


def test_each_post_names_its_sender_and_shows_its_kind(
    slack: SlackApi, tmp_path: Path
) -> None:
    """Name the sender from the subject labels, with an icon for the kind of post."""
    send_transition(FAILURE)
    send_transition(RECOVERY)
    store = FileAlertStateStore(tmp_path / "digest-state.json")
    webhook.notify_digest_webhooks(_digest_context(), state=store.load(), state_owner=store)

    assert [(p["username"], p["icon_emoji"]) for p in slack.payloads] == [
        ("IHV test", ":rotating_light:"),
        ("IHV test", ":white_check_mark:"),
        ("IHV Prometheus", ":clipboard:"),
    ]


@pytest.mark.parametrize(
    ("prefix", "username"),
    [
        ("[IHV][Mac Studio][Deadman]", "IHV Mac Studio Deadman"),
        ("probe", "probe"),
        ("", "IHV"),
    ],
)
def test_a_warning_failure_has_the_warning_icon_and_the_labels_as_its_name(
    prefix: str, username: str
) -> None:
    """Join bracketed labels with spaces, keep a plain prefix, and name a blank one IHV."""
    context = replace(_digest_context(), subject_prefix=prefix)

    assert webhook._slack_sender(context, "failure") == {
        "username": username,
        "icon_emoji": ":warning:",
    }


def test_the_incoming_webhook_route_sends_no_sender_fields(
    slack: SlackApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the webhook payload as before, because an incoming webhook fixes its sender."""
    monkeypatch.delenv("SLACK_BOT_TOKEN")
    send_transition(FAILURE)
    send_transition(RECOVERY)

    assert [r.full_url for r in slack.requests] == [
        "https://hooks.slack.com/services/test"
    ] * 2
    assert all("username" not in json.loads(r.data) for r in slack.requests)


def test_a_digest_with_slack_blocks_posts_them_with_a_short_notification_text(
    slack: SlackApi, tmp_path: Path
) -> None:
    """Post the formatted blocks of the digest owner, and keep the digest thread."""
    blocks = ({"type": "header", "text": {"type": "plain_text", "text": "Alert Digest"}},)
    context = replace(
        _digest_context(),
        body="Alert digest 07:00 PST: 2 warning alerts\nWindow: x",
        slack_blocks=blocks,
    )
    store = FileAlertStateStore(tmp_path / "digest-state.json")
    for _ in range(2):
        webhook.notify_digest_webhooks(context, state=store.load(), state_owner=store)

    first, second = slack.payloads
    assert first["blocks"] == list(blocks)
    assert first["text"] == (
        "[WARNING][IHV][Prometheus] Alert Digest\nAlert digest 07:00 PST: 2 warning alerts"
    )
    assert second["thread_ts"] == "1700000000.000001"
