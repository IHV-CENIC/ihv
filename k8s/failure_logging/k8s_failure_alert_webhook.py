"""Deliver optional dashboard webhook alerts with independent transition state.

Digest posts have no transition state. The digest owner records the window it delivered.
A failed digest post is sent again in the same run, because no later run sends that digest.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any
import urllib.parse
import urllib.request

from common.config.environment import positive_int_env
from k8s.failure_logging.k8s_failure_alert_notification import (
    AlertMessageContext,
    select_notification_kind,
)
from k8s.failure_logging.k8s_failure_alert_state import previous_status, record_status
from k8s.failure_logging.k8s_failure_alert_state_runtime import (
    StateOwner,
    persist_transition_state,
)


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
    state_owner: StateOwner,
    send_recovery_alerts: bool,
    channel_name: str,
    url: str,
) -> None:
    """Send a selected transition without changing SMTP delivery state.

    An unset URL disables this channel. Failed requests leave its prior status intact,
    so the next observation can retry. Errors omit URLs, tokens, and response bodies.
    The receiver must accept JSON and return a 2xx response. Delivery can repeat after
    an ambiguous transport failure or a failed state write.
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
        kind = select_notification_kind(
            context.status,
            previous_status(channel, **identity),
            send_recovery_alerts=send_recovery_alerts,
        )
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
                    f"IHV Kubernetes {kind.upper()}\n"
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
            _post_json(url, payload, timeout=timeout, channel_name=channel_name)
        record_status(
            channel,
            **identity,
            status=context.status,
            exit_code=context.exit_code,
            reason=context.reason,
        )
        persist_transition_state(state_owner, state)
    except (OSError, ValueError, RuntimeError):
        print(
            "WARNING: webhook delivery or state write failed. "
            "Check endpoint configuration and receiver health.",
            file=sys.stderr,
        )


def notify_webhook(
    context: AlertMessageContext,
    *,
    state: dict[str, Any],
    state_owner: StateOwner,
    send_recovery_alerts: bool,
) -> None:
    """Deliver generic and Slack webhooks with independent transition state.

    Slack uses its incoming webhook URL for authentication and channel routing.
    Workspace and channel labels are informational and cannot override that route.
    Each channel can fail or retry without suppressing another channel.
    """
    for channel_name, variable in _WEBHOOK_CHANNELS:
        _notify_channel(
            context,
            state=state,
            state_owner=state_owner,
            send_recovery_alerts=send_recovery_alerts,
            channel_name=channel_name,
            url=os.environ.get(variable, "").strip(),
        )


def _post_digest(
    url: str, payload: dict[str, Any], *, channel_name: str, attempts: int, delay: int
) -> bool:
    """Post one digest payload and return whether the receiver accepted it.

    A failed or rejected request is sent again after ``delay`` seconds, up to ``attempts``
    requests in all. An invalid endpoint or timeout setting gets no request.
    """

    try:
        timeout = _endpoint_timeout(url)
        for attempt in range(attempts):
            if attempt:
                time.sleep(delay)
            try:
                _post_json(url, payload, timeout=timeout, channel_name=channel_name)
            except OSError:
                continue
            return True
    except ValueError:
        pass
    return False


def notify_digest_webhooks(context: AlertMessageContext) -> None:
    """Post one digest to each configured generic and Slack webhook.

    A blank URL disables its channel. A failed post is sent again, up to
    ``FAILURE_ALERT_WEBHOOK_ATTEMPTS`` requests in all (default 3), with
    ``FAILURE_ALERT_WEBHOOK_RETRY_DELAY_SECONDS`` between them (default 5). These settings
    apply to digest posts only. A channel that fails every attempt prints one warning and does
    not stop the other channel. A post can repeat after an ambiguous transport failure.

    Args:
        context: Digest identity, with its title as ``reason`` and its text as ``body``.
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
        url = os.environ.get(variable, "").strip()
        if not url:
            continue
        if channel_name == "slack":
            text = f"{context.subject_prefix} {context.reason}\n\n{context.body}"
            payload: dict[str, Any] = {
                "text": text,
                "blocks": _slack_blocks(text),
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
        if not _post_digest(
            url, payload, channel_name=channel_name, attempts=attempts, delay=delay
        ):
            print(
                f"WARNING: webhook delivery failed for the {channel_name} digest post. "
                "Check endpoint configuration and receiver health.",
                file=sys.stderr,
            )
