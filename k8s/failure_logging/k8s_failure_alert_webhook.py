"""Deliver optional dashboard webhook alerts with independent transition state."""

from __future__ import annotations

import json
import os
import sys
from typing import Any
import urllib.parse
import urllib.request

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
            headers = {"Content-Type": "application/json"}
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
            token = (
                os.environ.get("FAILURE_ALERT_WEBHOOK_TOKEN", "")
                if channel_name == "webhook"
                else ""
            )
            if token:
                headers["Authorization"] = f"Bearer {token}"
            request = urllib.request.Request(
                url, data=json.dumps(payload).encode(), headers=headers, method="POST"
            )
            with urllib.request.build_opener(_NoRedirect()).open(
                request, timeout=timeout
            ) as response:
                if not 200 <= response.status < 300:
                    raise OSError("Webhook rejected the alert")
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
    for channel_name, variable in (
        ("webhook", "FAILURE_ALERT_WEBHOOK_URL"),
        ("slack", "SLACK_WEBHOOK_URL"),
    ):
        _notify_channel(
            context,
            state=state,
            state_owner=state_owner,
            send_recovery_alerts=send_recovery_alerts,
            channel_name=channel_name,
            url=os.environ.get(variable, "").strip(),
        )
