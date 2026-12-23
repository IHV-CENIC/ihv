"""Deliver optional dashboard webhook alerts with independent transition state.

Digest posts have no transition state. The digest owner records the window it delivered.
A failed digest post is sent again in the same run, because no later run sends that digest.

Slack has two routes. An incoming webhook (``SLACK_WEBHOOK_URL``) posts each message on its
own. A bot token (``SLACK_BOT_TOKEN``) with the ``chat:write`` scope posts through the
Slack Web API to ``SLACK_ALERT_CHANNEL``. That route gets the ``ts`` of each post, so it keeps
each alert in one Slack thread with the rules of :mod:`k8s.alerting.threads`. The bot token
takes precedence, and a blank ``SLACK_WEBHOOK_URL`` still turns Slack off.

Two more scopes give each bot post more signs. With ``chat:write.customize``, each post has
a sender name from the subject labels and an icon for its kind. With ``reactions:write``, a
recovery marks the first post of its thread with a check mark, and a new failure in that
thread removes the mark. A mark that fails prints one warning and changes no alert state.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import json
import os
import re
import sys
import time
from typing import Any, NamedTuple
import urllib.parse
import urllib.request

from common.config.environment import positive_int_env
from k8s.alerting.notification import (
    AlertMessageContext,
    NotificationKind,
    base_subject,
    select_notification_kind,
)
from k8s.alerting.state import (
    STATUS_OK,
    previous_status,
    record_status,
    record_thread,
    status_record,
)
from k8s.alerting.state_runtime import AlertStateStore
from k8s.alerting.threads import slack_thread_ts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Reject redirects so webhook credentials stay at the configured endpoint."""

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        """Refuse every redirect, including redirects to another HTTPS host."""

        return None


_WEBHOOK_CHANNELS = (
    ("webhook", "FAILURE_ALERT_WEBHOOK_URL"),
    ("slack", "SLACK_WEBHOOK_URL"),
)
SLACK_API_BASE = "https://slack.com/api/"
SLACK_API_URL = f"{SLACK_API_BASE}chat.postMessage"
RECOVERED_REACTION = "white_check_mark"
_SLACK_ICONS = {
    "critical": ":rotating_light:",
    "warning": ":warning:",
    "recovery": ":white_check_mark:",
    "digest": ":clipboard:",
}
_SLACK_USERNAME_CHARACTERS = 80
_SLACK_ERROR_CODE = re.compile(r"[a-z_]{1,64}")
_SLACK_BLOCK_CHARACTERS = 3000
DIGEST_POST_ATTEMPTS = 3
DIGEST_POST_RETRY_DELAY_SECONDS = 5
_SLACK_MAX_BLOCKS = 50


def _endpoint_timeout(url: str) -> int:
    """Validate one HTTPS webhook endpoint and return the request timeout in seconds."""

    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("Invalid webhook endpoint")
    timeout = int(os.environ.get("FAILURE_ALERT_WEBHOOK_TIMEOUT_SECONDS", "5"))
    if not 1 <= timeout <= 30:
        raise ValueError("Invalid webhook timeout")
    return timeout


def _post_json(url: str, payload: dict[str, Any], *, timeout: int, channel_name: str) -> None:
    """Post one JSON payload and require a 2xx answer without following redirects.

    Only the generic webhook channel sends the optional bearer token.
    """

    headers = {"Content-Type": "application/json"}
    token = (
        os.environ.get("FAILURE_ALERT_WEBHOOK_TOKEN", "") if channel_name == "webhook" else ""
    )
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers=headers, method="POST"
    )
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        if not 200 <= response.status < 300:
            raise OSError("Webhook rejected the alert")


class SlackApiError(OSError):
    """The Slack Web API refused a post.

    The message holds only the Slack error name, which matches ``[a-z_]{1,64}``. It never
    holds the token, the channel, or other parts of the answer.

    Attributes:
        code: Slack error name, such as ``not_in_channel``, or ``unknown``.
    """

    def __init__(self, code: str) -> None:
        super().__init__(f"Slack API error {code}")
        self.code = code


def _channel_route(channel_name: str, variable: str) -> tuple[str, str]:
    """Return the endpoint and the Slack bot token of one channel.

    The webhook URL turns each channel on or off, so a blank ``SLACK_WEBHOOK_URL`` keeps Slack
    off even with a bot token. For Slack, a bot token then selects the Web API.

    Args:
        channel_name: ``webhook`` or ``slack``.
        variable: Environment variable that holds the webhook URL of the channel.

    Returns:
        The endpoint, empty when the channel is off, and the bot token or an empty string.
    """

    url = os.environ.get(variable, "").strip()
    token = os.environ.get("SLACK_BOT_TOKEN", "").strip() if channel_name == "slack" else ""
    if url and token:
        return SLACK_API_URL, token
    return url, ""


class SlackPost(NamedTuple):
    """One accepted Slack post.

    Attributes:
        ts: Slack ``ts`` of the post.
        channel: Channel ID from the answer, or the configured channel when the answer has
            none. Slack answers with the ID also for a post to a ``#name``.
    """

    ts: str
    channel: str


def _call_slack(
    method: str, body: dict[str, Any], *, token: str, timeout: int
) -> dict[str, Any]:
    """Call one Slack Web API method and return its answer.

    Raises:
        ValueError: If the answer is not JSON.
        SlackApiError: If Slack refuses the call. The error has no token or channel.
        OSError: If the transport fails or the HTTP status is not 2xx.
    """

    request = urllib.request.Request(
        f"{SLACK_API_BASE}{method}",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        if not 200 <= response.status < 300:
            raise OSError("Slack rejected the alert")
        answer = json.loads(response.read() or b"{}")
    if not isinstance(answer, dict):
        raise SlackApiError("unknown")
    if answer.get("ok") is not True:
        error = answer.get("error")
        valid = isinstance(error, str) and _SLACK_ERROR_CODE.fullmatch(error)
        raise SlackApiError(str(error) if valid else "unknown")
    return answer


def _post_slack_message(payload: dict[str, Any], *, token: str, timeout: int) -> SlackPost:
    """Post one message with the Slack Web API and return its ``ts`` and channel ID.

    Raises:
        ValueError: If ``SLACK_ALERT_CHANNEL`` is blank or the answer is not JSON.
        SlackApiError: If Slack refuses the post. The error has no token or channel.
        OSError: If the transport fails or the HTTP status is not 2xx.
    """

    channel = os.environ.get("SLACK_ALERT_CHANNEL", "").strip()
    if not channel:
        raise ValueError("SLACK_ALERT_CHANNEL is required with SLACK_BOT_TOKEN")
    answer = _call_slack(
        "chat.postMessage", {**payload, "channel": channel}, token=token, timeout=timeout
    )
    ts = answer.get("ts")
    if not isinstance(ts, str) or not ts:
        raise SlackApiError("unknown")
    posted = answer.get("channel")
    return SlackPost(ts, posted if isinstance(posted, str) and posted else channel)


def _slack_sender(context: AlertMessageContext, kind: NotificationKind) -> dict[str, str]:
    """Return the sender name and icon of one bot post (scope ``chat:write.customize``).

    The name joins the subject labels, such as ``IHV Prometheus`` for ``[IHV][Prometheus]``.
    The icon shows the kind: a recovery or a digest, else the severity of the failure.
    """

    prefix = context.subject_prefix.strip()
    labels = re.findall(r"\[([^\]]*)\]", prefix) if prefix.startswith("[") else [prefix]
    username = " ".join(label.strip() for label in labels if label.strip()) or "IHV"
    icon = _SLACK_ICONS.get(kind) or _SLACK_ICONS.get(
        context.severity, _SLACK_ICONS["warning"]
    )
    return {"username": username[:_SLACK_USERNAME_CHARACTERS], "icon_emoji": icon}


def _mark_slack_thread(
    post: SlackPost, thread_ts: str, *, recovered: bool, token: str, timeout: int
) -> None:
    """Add or remove the recovered mark on the first post of a thread (``reactions:write``).

    The mark is a sign only. A mark that is already there, or already gone, is no error. Any
    other failure prints one warning without the token or channel, and changes no state.
    """

    method, done = (
        ("reactions.add", "already_reacted")
        if recovered
        else ("reactions.remove", "no_reaction")
    )
    body = {"channel": post.channel, "timestamp": thread_ts, "name": RECOVERED_REACTION}
    try:
        _call_slack(method, body, token=token, timeout=timeout)
    except SlackApiError as error:
        if error.code != done:
            _warn_mark_failure(error)
    except (OSError, ValueError) as error:
        _warn_mark_failure(error)


def _warn_mark_failure(error: Exception) -> None:
    """Print one warning for a thread mark that failed, with the Slack error name only."""

    detail = f" {error}." if isinstance(error, SlackApiError) else ""
    print(
        f"WARNING: the Slack thread mark failed.{detail} Check the reactions:write scope.",
        file=sys.stderr,
    )


def _slack_thread_fields(
    channel_state: dict[str, Any],
    context: AlertMessageContext,
    kind: NotificationKind,
) -> dict[str, Any]:
    """Return the ``thread_ts`` and ``reply_broadcast`` fields of the next Slack post.

    A failure or a digest that continues a thread is also shown in the channel, as a new email
    brings its conversation back to the top of the inbox. A recovery stays in the thread.
    """

    thread_ts = slack_thread_ts(
        status_record(
            channel_state,
            namespace=context.namespace,
            resource_type=context.resource_type,
            resource_name=context.resource_name,
        ),
        severity=context.severity,
        kind=kind,
        now=datetime.now(UTC),
    )
    if not thread_ts:
        return {}
    return {"thread_ts": thread_ts, "reply_broadcast": kind != "recovery"}


def _record_slack_thread(
    channel_state: dict[str, Any], context: AlertMessageContext, thread_ts: str
) -> None:
    """Store the ``ts`` of the first post of the thread in the Slack channel record."""

    record_thread(
        channel_state,
        namespace=context.namespace,
        resource_type=context.resource_type,
        resource_name=context.resource_name,
        thread={"ts": thread_ts},
    )


def _slack_blocks(text: str) -> list[dict[str, Any]]:
    """Split plain text into Slack section blocks at line ends where possible."""

    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > _SLACK_BLOCK_CHARACTERS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:_SLACK_BLOCK_CHARACTERS])
            line = line[_SLACK_BLOCK_CHARACTERS:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > _SLACK_BLOCK_CHARACTERS:
            chunks.append(current)
            candidate = line
        current = candidate
    if current or not chunks:
        chunks.append(current)
    if len(chunks) > _SLACK_MAX_BLOCKS:
        chunks = chunks[: _SLACK_MAX_BLOCKS - 1] + [
            "The message is too long for Slack. Read the email for the full text."
        ]
    return [
        {"type": "section", "text": {"type": "plain_text", "text": chunk, "emoji": False}}
        for chunk in chunks
    ]


def _notify_channel(
    context: AlertMessageContext,
    *,
    state: dict[str, Any],
    state_owner: AlertStateStore,
    send_recovery_alerts: bool,
    channel_name: str,
    url: str,
    bot_token: str = "",
) -> None:
    """Send a selected transition without changing SMTP delivery state.

    An unset URL disables this channel. Failed requests leave its prior status intact,
    so the next observation can retry. Errors omit URLs, tokens, and response bodies.
    The receiver must accept JSON and return a 2xx response. Delivery can repeat after
    an ambiguous transport failure or a failed state write. A Slack ``bot_token`` posts
    through the Web API and keeps the thread ``ts`` in the channel record.
    """

    if not url:
        return
    try:
        timeout = _endpoint_timeout(url)
        channel = state.setdefault(channel_name, {"resources": {}})
        identity = dict(
            namespace=context.namespace,
            resource_type=context.resource_type,
            resource_name=context.resource_name,
        )
        previous = previous_status(channel, **identity)
        kind = select_notification_kind(
            context.status, previous, send_recovery_alerts=send_recovery_alerts
        )
        thread_ts = ""
        post: SlackPost | None = None
        mark: bool | None = None
        if kind:
            payload: dict[str, Any] = {
                **identity,
                "status": context.status,
                "notification_kind": kind,
                "observed_at": context.observed_at,
                "reason": context.reason,
                "exit_code": context.exit_code,
                "pod_name": context.pod_name,
            }
            if channel_name == "slack":
                text = (
                    f"{base_subject(context, kind)}\n{kind.upper()}\n"
                    f"Resource: {context.namespace}/"
                    f"{context.resource_type}/{context.resource_name}\n"
                    f"Status: {context.status}\nReason: {context.reason}\n"
                    f"Exit code: {context.exit_code or 'n/a'}\n"
                    f"Pod: {context.pod_name or 'n/a'}\nObserved: {context.observed_at}"
                )
                payload = {
                    "text": text,
                    "blocks": [
                        {
                            "type": "section",
                            "text": {
                                "type": "plain_text",
                                "text": text[:3000],
                                "emoji": False,
                            },
                        }
                    ],
                    "mrkdwn": False,
                    "unfurl_links": False,
                    "unfurl_media": False,
                }
            if bot_token:
                fields = _slack_thread_fields(channel, context, kind)
                post = _post_slack_message(
                    {**payload, **fields, **_slack_sender(context, kind)},
                    token=bot_token,
                    timeout=timeout,
                )
                thread_ts = fields.get("thread_ts") or post.ts
                if kind == "recovery":
                    mark = True
                elif fields and previous == STATUS_OK:
                    mark = False
            else:
                _post_json(url, payload, timeout=timeout, channel_name=channel_name)
        record_status(
            channel,
            **identity,
            status=context.status,
            exit_code=context.exit_code,
            reason=context.reason,
        )
        if thread_ts:
            _record_slack_thread(channel, context, thread_ts)
        state_owner.write(state)
        if post is not None and mark is not None:
            _mark_slack_thread(
                post, thread_ts, recovered=mark, token=bot_token, timeout=timeout
            )
    except (OSError, ValueError, RuntimeError) as error:
        _warn_delivery_failure(error)


def _warn_delivery_failure(error: Exception) -> None:
    """Print one delivery warning without URLs, tokens, or response bodies."""

    detail = ""
    if isinstance(error, SlackApiError):
        detail = f" {error}."
    elif isinstance(error, ValueError) and "SLACK_ALERT_CHANNEL" in str(error):
        detail = f" {error}."
    print(
        f"WARNING: webhook delivery or state write failed.{detail} "
        "Check endpoint configuration and receiver health.",
        file=sys.stderr,
    )


def notify_webhook(
    context: AlertMessageContext,
    *,
    state: dict[str, Any],
    state_owner: AlertStateStore,
    send_recovery_alerts: bool,
) -> None:
    """Deliver generic and Slack webhooks with independent transition state.

    Without a bot token, Slack uses its incoming webhook URL for authentication and channel
    routing, and the workspace and channel labels are informational. With ``SLACK_BOT_TOKEN``,
    ``SLACK_ALERT_CHANNEL`` names the channel. Each channel can fail or retry without
    suppressing another channel.
    """
    for channel_name, variable in _WEBHOOK_CHANNELS:
        url, bot_token = _channel_route(channel_name, variable)
        _notify_channel(
            context,
            state=state,
            state_owner=state_owner,
            send_recovery_alerts=send_recovery_alerts,
            channel_name=channel_name,
            url=url,
            bot_token=bot_token,
        )


def _post_digest(
    url: str, post: Callable[[int], str], *, attempts: int, delay: int
) -> str | None:
    """Post one digest and return the post ``ts``, empty without one, or ``None`` on failure.

    A failed or rejected request is sent again after ``delay`` seconds, up to ``attempts``
    requests in all. An invalid endpoint or timeout setting gets no request.

    Args:
        url: Endpoint that ``post`` sends to, validated before the first request.
        post: Sends the payload with the given time-out and returns the ``ts``, if any.
        attempts: Most requests in all.
        delay: Seconds between requests.
    """

    try:
        timeout = _endpoint_timeout(url)
        for attempt in range(attempts):
            if attempt:
                time.sleep(delay)
            try:
                return post(timeout)
            except OSError:
                continue
    except ValueError:
        pass
    return None


def notify_digest_webhooks(
    context: AlertMessageContext,
    *,
    state: dict[str, Any] | None = None,
    state_owner: AlertStateStore | None = None,
) -> None:
    """Post one digest to each configured generic and Slack webhook.

    A blank URL disables its channel. A failed post is sent again, up to
    ``FAILURE_ALERT_WEBHOOK_ATTEMPTS`` requests in all (default 3), with
    ``FAILURE_ALERT_WEBHOOK_RETRY_DELAY_SECONDS`` between them (default 5). These settings
    apply to digest posts only. A channel that fails every attempt prints one warning and does
    not stop the other channel. A post can repeat after an ambiguous transport failure.

    With a Slack bot token and a ``state``, each digest of one identity continues one Slack
    thread. The thread ``ts`` is kept in the ``slack`` part of ``state``.

    Args:
        context: Digest identity, with its title as ``reason`` and its text as ``body``.
        state: Mutable state document of the digest owner. Without it, Slack posts do not
            thread.
        state_owner: Store that persists ``state`` after a threaded Slack post.
    """

    attempts = positive_int_env(
        "FAILURE_ALERT_WEBHOOK_ATTEMPTS",
        DIGEST_POST_ATTEMPTS,
        blank_as_missing=True,
        invalid_as_default=True,
    )
    delay = positive_int_env(
        "FAILURE_ALERT_WEBHOOK_RETRY_DELAY_SECONDS",
        DIGEST_POST_RETRY_DELAY_SECONDS,
        blank_as_missing=True,
        invalid_as_default=True,
    )
    for channel_name, variable in _WEBHOOK_CHANNELS:
        url, bot_token = _channel_route(channel_name, variable)
        if not url:
            continue
        if channel_name == "slack":
            subject = base_subject(context, "digest")
            text = f"{subject}\n\n{context.body}"
            if context.slack_blocks:
                headline = context.body.split("\n", 1)[0]
                text = f"{subject}\n{headline}"
            payload: dict[str, Any] = {
                "text": text,
                "blocks": list(context.slack_blocks) or _slack_blocks(text),
                "mrkdwn": False,
                "unfurl_links": False,
                "unfurl_media": False,
            }
        else:
            payload = {
                "namespace": context.namespace,
                "resource_type": context.resource_type,
                "resource_name": context.resource_name,
                "status": context.status,
                "notification_kind": "digest",
                "observed_at": context.observed_at,
                "reason": context.reason,
                "text": context.body,
                "pod_name": context.pod_name,
            }
        if bot_token:
            _notify_slack_digest(
                context,
                payload,
                token=bot_token,
                state=state,
                state_owner=state_owner,
                attempts=attempts,
                delay=delay,
            )
            continue

        def post(
            timeout: int,
            url: str = url,
            payload: dict[str, Any] = payload,
            channel_name: str = channel_name,
        ) -> str:
            _post_json(url, payload, timeout=timeout, channel_name=channel_name)
            return ""

        if _post_digest(url, post, attempts=attempts, delay=delay) is None:
            _warn_digest_failure(channel_name)


def _warn_digest_failure(channel_name: str) -> None:
    """Print one warning for a digest post that failed every attempt."""

    print(
        f"WARNING: webhook delivery failed for the {channel_name} digest post. "
        "Check endpoint configuration and receiver health.",
        file=sys.stderr,
    )


def _notify_slack_digest(
    context: AlertMessageContext,
    payload: dict[str, Any],
    *,
    token: str,
    state: dict[str, Any] | None,
    state_owner: AlertStateStore | None,
    attempts: int,
    delay: int,
) -> None:
    """Post one digest with the Slack Web API, as a reply in its thread when one is stored."""

    if not os.environ.get("SLACK_ALERT_CHANNEL", "").strip():
        _warn_delivery_failure(
            ValueError("SLACK_ALERT_CHANNEL is required with SLACK_BOT_TOKEN")
        )
        return
    channel: dict[str, Any] = {}
    if state is not None and state_owner is not None:
        channel = state.setdefault("slack", {"resources": {}})
    fields = _slack_thread_fields(channel, context, "digest")
    sender = _slack_sender(context, "digest")
    ts = _post_digest(
        SLACK_API_URL,
        lambda timeout: (
            _post_slack_message(
                {**payload, **fields, **sender}, token=token, timeout=timeout
            ).ts
        ),
        attempts=attempts,
        delay=delay,
    )
    if ts is None:
        _warn_digest_failure("slack")
        return
    if state is None or state_owner is None:
        return
    record_status(
        channel,
        namespace=context.namespace,
        resource_type=context.resource_type,
        resource_name=context.resource_name,
        status=context.status,
        exit_code="",
        reason=context.reason,
    )
    _record_slack_thread(channel, context, fields.get("thread_ts") or ts)
    try:
        state_owner.write(state)
    except (OSError, ValueError, RuntimeError) as error:
        _warn_delivery_failure(error)
