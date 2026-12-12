"""Persist SMTP delivery audit records through the authenticated IHV event archive."""

from __future__ import annotations

from dataclasses import dataclass
import json
import time
from typing import Any, Mapping
import urllib.error
import urllib.request
from uuid import uuid4

from common.config.environment import positive_int_env, text_env
from common.values.time_helpers import utc_now_iso


AUDIT_OUTBOX_KEY = "alert_delivery_audit_outbox"
_AUDIT_URL_ENV = "FAILURE_ALERT_AUDIT_URL"
_AUDIT_TOKEN_ENV = "FAILURE_ALERT_AUDIT_TOKEN"


@dataclass(frozen=True)
class AlertDeliveryAuditSettings:
    """Validated authenticated audit-archive transport settings."""

    url: str
    token: str
    timeout_seconds: int
    attempts: int
    retry_delay_seconds: int

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "AlertDeliveryAuditSettings | None":
        """Return configured audit settings or ``None`` when auditing is not configured.

        A partial URL/token pair is rejected so a notification owner cannot silently believe
        that it is retaining delivery history.
        """

        url = text_env(_AUDIT_URL_ENV, environ=environ)
        token = text_env(_AUDIT_TOKEN_ENV, environ=environ)
        if not url and not token:
            return None
        missing = [
            name
            for name, value in ((_AUDIT_URL_ENV, url), (_AUDIT_TOKEN_ENV, token))
            if not value
        ]
        if missing:
            raise ValueError("Missing alert delivery audit setting: " + ", ".join(missing))
        return cls(
            url=url,
            token=token,
            timeout_seconds=positive_int_env(
                "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS",
                5,
                environ,
                blank_as_missing=True,
            ),
            attempts=positive_int_env(
                "FAILURE_ALERT_AUDIT_ATTEMPTS",
                2,
                environ,
                blank_as_missing=True,
            ),
            retry_delay_seconds=positive_int_env(
                "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS",
                1,
                environ,
                blank_as_missing=True,
            ),
        )


def new_delivery_record(
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
    status: str,
    notification_kind: str,
    reason: str,
    observed_at: str,
    sender: str,
    recipient: str,
    subject: str,
    pod_name: str,
) -> dict[str, Any]:
    """Return one prepared, uniquely identifiable SMTP delivery audit record."""

    delivery_id = str(uuid4())
    prepared_at = utc_now_iso(timespec="seconds")
    return {
        "schemaVersion": 1,
        "deduplicationId": delivery_id,
        "deliveryId": delivery_id,
        "messageId": f"<{delivery_id}@ihv-cenic.org>",
        "time": prepared_at,
        "preparedAt": prepared_at,
        "smtpAcceptedAt": None,
        "deliveryStatus": "prepared",
        "transport": "smtp",
        "namespace": namespace,
        "resourceType": resource_type,
        "resourceName": resource_name,
        "status": status,
        "notificationKind": notification_kind,
        "reason": reason,
        "observedAt": observed_at,
        "sender": sender,
        "recipient": recipient,
        "subject": subject,
        "podName": pod_name,
    }


def smtp_accepted_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return the same delivery identity marked accepted by the SMTP server."""

    accepted = dict(record)
    accepted["deliveryStatus"] = "smtp-accepted"
    accepted["smtpAcceptedAt"] = utc_now_iso(timespec="seconds")
    return accepted


def enqueue_delivery(state: dict[str, Any], record: Mapping[str, Any]) -> None:
    """Retain one SMTP-accepted record until its archive update succeeds."""

    outbox = state.get(AUDIT_OUTBOX_KEY)
    if not isinstance(outbox, dict):
        outbox = {}
        state[AUDIT_OUTBOX_KEY] = outbox
    outbox[str(record["deliveryId"])] = dict(record)


def pending_deliveries(state: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return well-formed pending audit records in stable delivery-ID order."""

    outbox = state.get(AUDIT_OUTBOX_KEY)
    if not isinstance(outbox, Mapping):
        return ()
    return tuple(
        dict(value)
        for key, value in sorted(outbox.items())
        if isinstance(key, str) and isinstance(value, Mapping)
    )


def acknowledge_delivery(state: dict[str, Any], delivery_id: str) -> None:
    """Remove one successfully archived delivery from the durable outbox."""

    outbox = state.get(AUDIT_OUTBOX_KEY)
    if not isinstance(outbox, dict):
        return
    outbox.pop(delivery_id, None)
    if not outbox:
        state.pop(AUDIT_OUTBOX_KEY, None)


def record_delivery(
    settings: AlertDeliveryAuditSettings,
    record: Mapping[str, Any],
) -> None:
    """Create or update one idempotent delivery record in the audit archive."""

    body = json.dumps(dict(record), separators=(",", ":"), sort_keys=True).encode("utf-8")
    request = urllib.request.Request(
        settings.url,
        data=body,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {settings.token}",
            "Content-Type": "application/json",
            "User-Agent": "ihv-alert-delivery-audit/1",
        },
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(1, settings.attempts + 1):
        try:
            _send_audit_record(request, timeout_seconds=settings.timeout_seconds)
            return
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            last_error = exc
            if attempt < settings.attempts:
                time.sleep(settings.retry_delay_seconds)
    raise RuntimeError(
        f"alert delivery audit failed after {settings.attempts} attempts: {last_error}"
    ) from last_error


def _send_audit_record(request: urllib.request.Request, *, timeout_seconds: int) -> None:
    """Send one audit request and require the archive's accepted status.

    The record is idempotent, so a retry after an ambiguous failure cannot create a
    second delivery entry. That is what makes the caller's retry loop safe.

    Args:
        request: Prepared audit request.
        timeout_seconds: Request timeout.

    Raises:
        RuntimeError: If the archive answers with any status other than 204.
        OSError: If the request cannot complete.
        urllib.error.URLError: If the archive cannot be reached.
    """

    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        if response.status != 204:
            raise RuntimeError(
                f"alert delivery audit returned HTTP {response.status}; expected 204"
            )


__all__ = [
    "AUDIT_OUTBOX_KEY",
    "AlertDeliveryAuditSettings",
    "acknowledge_delivery",
    "enqueue_delivery",
    "new_delivery_record",
    "pending_deliveries",
    "record_delivery",
    "smtp_accepted_record",
]
