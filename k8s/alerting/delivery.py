"""Compose, audit, send, and durably record one accepted failure-alert delivery.

Delivery is the only step that talks to both SMTP and the audit transport, so it owns the
ordering that makes an accepted send recoverable: the audit record is written before the
message leaves, the transition status and an SMTP-accepted record are persisted immediately
after acceptance, and the record is acknowledged only once the audit transport confirms it. A
crash between any two of those steps leaves a pending record that
:func:`k8s.alerting.audit.pending_deliveries` replays.

Delivery also keeps each alert identity in one email thread. It asks
:func:`k8s.alerting.threads.plan_email_thread` for the thread of the message, sends the message
with that subject and its reply headers, and stores the thread with the transition status in
the same state write.

Audit and SMTP calls go through their module objects so operational tests keep the existing
substitution seam. Notification selection belongs to
:mod:`k8s.alerting.notification`; backend selection belongs to
:mod:`k8s.alerting.state_runtime`; transition policy belongs to
:mod:`k8s.alerting.send_failure_alert`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from k8s.alerting import audit as _audit
from k8s.alerting import smtp as _smtp
from k8s.alerting.notification import (
    AlertMessageContext,
    NotificationKind,
    base_subject,
    build_message as _build_message,
    opened_at,
)
from k8s.alerting.state import record_status, record_thread, status_record
from k8s.alerting.state_runtime import AlertStateStore
from k8s.alerting.threads import plan_email_thread


def deliver_alert(
    context: AlertMessageContext,
    *,
    notification_kind: NotificationKind,
    audit_settings: _audit.AlertDeliveryAuditSettings,
    state: dict[str, Any],
    state_owner: AlertStateStore,
) -> str:
    """Send one alert and durably record that the SMTP server accepted it.

    Args:
        context: Rendered identity, status, timing, and subject values for the message.
        notification_kind: Selected ``failure``, ``recovery``, or ``digest`` notification.
        audit_settings: Configured audit transport; delivery is never attempted without one.
        state: Mutable transition-state document updated in place.
        state_owner: File or annotation store that persists ``state``.

    Returns:
        The recipient address the message was accepted for.

    Raises:
        OSError: If SMTP delivery fails.
        RuntimeError: If the audit transport rejects a record.
        ValueError: If the configured SMTP settings are incomplete.

    Side Effects:
        Sends one email, writes two audit records, and persists transition state twice.
    """

    smtp_settings = _smtp.SmtpSettings.from_env()
    identity = dict(
        namespace=context.namespace,
        resource_type=context.resource_type,
        resource_name=context.resource_name,
    )
    thread = plan_email_thread(
        status_record(state, **identity),
        base_subject=base_subject(context, notification_kind),
        severity=context.severity,
        kind=notification_kind,
        opened_at=opened_at(context),
        now=datetime.now(UTC),
    )
    message = _build_message(context, notification_kind, smtp_settings, thread)
    audit_record = _audit.new_delivery_record(
        namespace=context.namespace,
        resource_type=context.resource_type,
        resource_name=context.resource_name,
        status=context.status,
        notification_kind=notification_kind,
        reason=context.reason,
        observed_at=context.observed_at,
        sender=smtp_settings.from_address,
        recipient=smtp_settings.to_address,
        subject=str(message["Subject"]),
        pod_name=context.pod_name,
    )
    message["Message-ID"] = str(audit_record["messageId"])
    _audit.record_delivery(audit_settings, audit_record)
    _smtp.send_message(message, smtp_settings)
    record_status(
        state,
        **identity,
        status=context.status,
        exit_code=context.exit_code,
        reason=context.reason,
    )
    record_thread(
        state, **identity, thread=thread.after(str(message["Message-ID"])).to_record()
    )
    audit_record = _audit.smtp_accepted_record(audit_record)
    _audit.enqueue_delivery(state, audit_record)
    state_owner.write(state)
    _audit.record_delivery(audit_settings, audit_record)
    _audit.acknowledge_delivery(state, str(audit_record["deliveryId"]))
    state_owner.write(state)
    return smtp_settings.to_address


__all__ = ["deliver_alert"]
