"""Select Kubernetes failure-alert notifications and compose their messages.

A subject holds no status word, so a failure, its repeats, and its recovery can share one
email thread. It starts with labels, such as ``[CRITICAL][IHV][Prometheus]``, the severity
first. A readable title from :mod:`k8s.alerting.titles` follows. The first body line gives the
status in words, such as ``Recovered:``, and a mail client shows it in the conversation list.
:mod:`k8s.alerting.threads` selects the thread and its exact subject.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Literal

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.alerting.smtp import SmtpSettings
from k8s.alerting.state import (
    STATUS_FAILING,
    STATUS_OK,
    resource_label,
)
from k8s.alerting.threads import (
    SEVERITY_CRITICAL,
    EmailThread,
    Severity,
    new_email_thread,
)
from k8s.alerting.titles import alert_title


NotificationKind = Literal["failure", "recovery", "digest"]
_DIGEST_BODY_LIMIT = 100_000
_DETAILS_CHARACTERS = 4000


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
        subject_prefix: Subject labels after the severity label, such as
            ``[IHV][Prometheus]``.
        body: Complete message text of a digest. Transitions leave it empty.
        severity: ``critical`` for a subject unique to each incident, ``warning`` for one
            generic subject that stacks.
        slack_blocks: Optional Slack Block Kit blocks of a digest. Slack posts them in place
            of the text blocks that :mod:`k8s.alerting.webhook` makes from ``body``.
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
    severity: Severity = SEVERITY_CRITICAL
    slack_blocks: tuple[dict[str, Any], ...] = ()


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


def read_details(path_value: str, *, characters: int = _DETAILS_CHARACTERS) -> str:
    """Return the tail of an optional details file.

    Args:
        path_value: Optional path of captured stderr or of JSON details.
        characters: Most characters to return. The email body uses 4000.

    Returns:
        The last ``characters`` of the stripped file, or an empty string when the path is
        blank, the file does not exist, or the file has only white space.
    """

    if not path_value or not Path(path_value).exists():
        return ""
    content = Path(path_value).read_text(encoding="utf-8", errors="replace").strip()
    return content[-characters:]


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
    return read_details(path_value) or f"Details file was empty: {path}"


def alert_headline(context: AlertMessageContext, notification_kind: NotificationKind) -> str:
    """Return the first body line, which gives the status in words and the alert title.

    Args:
        context: Alert identity and exit code.
        notification_kind: Selected failure or recovery notification. A digest has its title.

    Returns:
        A line such as ``Failed with exit code 2: CronJob - Example`` or
        ``Recovered: CronJob - Example``.
    """

    if notification_kind == "digest":
        return context.reason
    title = alert_title(context.resource_type, context.resource_name)
    if notification_kind == "recovery":
        return f"Recovered: {title}"
    exit_code = f" with exit code {context.exit_code}" if context.exit_code else ""
    return f"Failed{exit_code}: {title}"


def base_subject(context: AlertMessageContext, notification_kind: NotificationKind) -> str:
    """Return the subject labels and the alert title, without a status word or time.

    Args:
        context: Alert identity, severity, and subject labels.
        notification_kind: Selected failure, recovery, or digest notification.

    Returns:
        The severity label, the configured labels, and the digest title or the readable
        alert title, such as ``[CRITICAL][IHV][Prometheus] Prometheus Alert - IHV CronJob Run
        Failed (ihv-mcp-restart)``.
    """

    labels = f"[{context.severity.upper()}]"
    prefix = context.subject_prefix.strip()
    if prefix:
        labels += prefix if prefix.startswith("[") else f" {prefix}"
    if notification_kind == "digest":
        return f"{labels} {context.reason}"
    return f"{labels} {alert_title(context.resource_type, context.resource_name)}"


def opened_at(context: AlertMessageContext) -> datetime:
    """Return the observation time of the context, or now when it is not a valid time.

    Args:
        context: Alert context whose ``observed_at`` names the event time.

    Returns:
        An aware UTC time.
    """

    try:
        return parse_aware_rfc3339_utc(context.observed_at)
    except ValueError:
        return datetime.now(UTC)


def build_message(
    context: AlertMessageContext,
    notification_kind: NotificationKind,
    smtp_settings: SmtpSettings,
    thread: EmailThread | None = None,
) -> EmailMessage:
    """Build the SMTP message for one selected status transition.

    A digest uses its body as the text. The body is not cut to the tail limit of stderr
    details.

    Args:
        context: Workload identity, status, diagnostics, and observation values.
        notification_kind: Selected failure, recovery, or digest notification.
        smtp_settings: Validated sender and recipient envelope settings.
        thread: Thread that gives the subject and reply headers. When omitted, the message
            opens a new thread for the severity of ``context``.

    Returns:
        Complete alert message ready for SMTP delivery, without its Message-ID.
    """

    if thread is None:
        thread = new_email_thread(
            base_subject(context, notification_kind),
            severity=context.severity,
            opened_at=opened_at(context),
        )
    message = EmailMessage()
    message["Subject"] = thread.subject
    message["From"] = smtp_settings.from_address
    message["To"] = smtp_settings.to_address
    for name, value in thread.reply_headers().items():
        message[name] = value
    if notification_kind == "digest":
        message.set_content(_digest_text(context))
        return message
    label = resource_label(
        context.namespace,
        context.resource_type,
        context.resource_name,
    )
    if notification_kind == "recovery":
        details = "The wrapped command completed successfully."
    else:
        details = _details_text(context.details_file)
    message.set_content(
        "\n".join(
            [
                alert_headline(context, notification_kind),
                "",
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


def _digest_text(context: AlertMessageContext) -> str:
    """Return the full digest text and the sending Pod.

    The body gives its own times in the digest time zone. The UTC observation time stays in
    the audit record only.
    """

    body = context.body
    if len(body) > _DIGEST_BODY_LIMIT:
        body = body[:_DIGEST_BODY_LIMIT] + "\n\nThe digest text was cut at its size limit."
    return "\n".join([body, "", f"Pod: {context.pod_name}"])


__all__ = [
    "AlertMessageContext",
    "alert_headline",
    "base_subject",
    "build_message",
    "opened_at",
    "read_details",
    "select_notification_kind",
    "status_reason",
]
