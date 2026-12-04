"""Select Kubernetes failure-alert notifications and compose their messages."""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

from k8s.failure_logging.k8s_failure_alert_smtp import SmtpSettings
from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    resource_label,
)


NotificationKind = Literal["failure", "recovery", "digest"]
_DIGEST_BODY_LIMIT = 100_000


@dataclass(frozen=True)
class AlertMessageContext:
    """Immutable values needed to compose one failure-alert message.

    Attributes:
        namespace: Kubernetes namespace containing the workload.
        resource_type: Kubernetes workload kind used in the stable identity.
        resource_name: Kubernetes workload name used in the stable identity.
        status: Current workload alert status.
        reason: Status-appropriate human-readable reason.
        exit_code: Optional wrapped-command exit code.
        details_file: Optional captured-stderr file.
        observed_at: Date-bearing UTC observation timestamp.
        pod_name: Pod that observed the workload status.
        subject_prefix: Exact operator-configured email subject prefix.
        body: Complete message text of a digest. Transitions leave it empty.
    """

    namespace: str
    resource_type: str
    resource_name: str
    status: str
    reason: str
    exit_code: str
    details_file: str
    observed_at: str
    pod_name: str
    subject_prefix: str
    body: str = ""


def status_reason(status: str, reason: str) -> str:
    """Return the status-appropriate reason persisted and rendered for an event.

    Args:
        status: Current workload status.
        reason: Caller-supplied reason.

    Returns:
        The canonical success reason for a default recovery, otherwise ``reason`` unchanged.
    """

    if status == STATUS_OK and reason == "wrapped command failed":
        return "wrapped command succeeded"
    return reason


def select_notification_kind(
    status: str,
    previous_status: str,
    *,
    send_recovery_alerts: bool,
) -> NotificationKind | None:
    """Select the notification required for one workload status transition.

    Args:
        status: Current workload status.
        previous_status: Last persisted workload status.
        send_recovery_alerts: Whether failing-to-OK transitions send mail.

    Returns:
        ``"failure"``, ``"recovery"``, or ``None`` when delivery is suppressed.
    """

    if status == STATUS_FAILING:
        return None if previous_status == STATUS_FAILING else "failure"
    if previous_status == STATUS_FAILING and send_recovery_alerts:
        return "recovery"
    return None


def _details_text(path_value: str) -> str:
    """Return a tail-bounded details block from an optional stderr file.

    Args:
        path_value: Optional captured-stderr path.

    Returns:
        Captured details or an explanation that no usable file exists.
    """

    if not path_value:
        return "No captured stderr details were provided."
    path = Path(path_value)
    if not path.exists():
        return f"Details file was not found: {path}"
    content = path.read_text(encoding="utf-8", errors="replace").strip()
    if not content:
        return f"Details file was empty: {path}"
    return content[-4000:]


def build_message(
    context: AlertMessageContext,
    notification_kind: NotificationKind,
    smtp_settings: SmtpSettings,
) -> EmailMessage:
    """Build the SMTP message for one selected status transition.

    A digest uses its reason as the subject and its body as the text. The body is not cut to
    the tail limit of stderr details.

    Args:
        context: Workload identity, status, diagnostics, and observation values.
        notification_kind: Selected failure, recovery, or digest notification.
        smtp_settings: Validated sender and recipient envelope settings.

    Returns:
        Complete alert message ready for SMTP delivery.
    """

    if notification_kind == "digest":
        return _digest_message(context, smtp_settings)
    label = resource_label(
        context.namespace,
        context.resource_type,
        context.resource_name,
    )
    exit_code = f" exit {context.exit_code}" if context.exit_code else ""
    if notification_kind == "recovery":
        subject = f"{context.subject_prefix} {label} recovered"
        details = "The wrapped command completed successfully."
    else:
        subject = f"{context.subject_prefix} {label} failed{exit_code}"
        details = _details_text(context.details_file)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_settings.from_address
    message["To"] = smtp_settings.to_address
    message.set_content(
        "\n".join(
            [
                f"Namespace: {context.namespace}",
                f"Target: {label}",
                f"Status: {context.status}",
                f"Observed at: {context.observed_at}",
                f"Exit code: {context.exit_code or 'unknown'}",
                f"Pod: {context.pod_name}",
                "",
                context.reason,
                "",
                details,
            ]
        )
    )
    return message


def _digest_message(context: AlertMessageContext, smtp_settings: SmtpSettings) -> EmailMessage:
    """Build one digest message with its full text and the sending Pod.

    The body gives its own times in the digest time zone. The UTC observation time stays in
    the audit record only.
    """

    body = context.body
    if len(body) > _DIGEST_BODY_LIMIT:
        body = body[:_DIGEST_BODY_LIMIT] + "\n\nThe digest text was cut at its size limit."
    message = EmailMessage()
    message["Subject"] = f"{context.subject_prefix} {context.reason}"
    message["From"] = smtp_settings.from_address
    message["To"] = smtp_settings.to_address
    message.set_content("\n".join([body, "", f"Pod: {context.pod_name}"]))
    return message


__all__ = [
    "AlertMessageContext",
    "build_message",
    "select_notification_kind",
    "status_reason",
]
