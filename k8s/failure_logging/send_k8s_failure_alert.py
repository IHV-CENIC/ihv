#!/usr/bin/env python3
"""Orchestrate transition-based SMTP alerts for wrapped Kubernetes job failures.

The failure-logging wrappers call this helper after a child command exits nonzero. SMTP
configuration comes from environment variables, usually populated by the
``jhub-hub-restart-email`` Secret. Missing alert configuration is treated as a skip so jobs
without the Secret keep their original failure behavior. This module owns transition policy
only: which transitions notify, and why one is skipped. Notification selection and message
composition belong to :mod:`k8s.failure_logging.k8s_failure_alert_notification`; the audited
SMTP send and
its durable record ordering belong to :mod:`k8s.failure_logging.k8s_failure_alert_delivery`;
persistence-backend selection belongs to
:mod:`k8s.failure_logging.k8s_failure_alert_state_runtime`. Helpers for Python monitors that
call this sender belong to :mod:`k8s.failure_logging.k8s_failure_alert_monitor`.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
import sys
from typing import Any

from k8s.failure_logging import k8s_failure_alert_audit as _audit
from k8s.failure_logging import k8s_failure_alert_smtp as _smtp
from k8s.failure_logging.k8s_failure_alert_delivery import deliver_alert as _deliver_alert
from k8s.failure_logging.k8s_failure_alert_webhook import notify_webhook as _notify_webhook
from k8s.failure_logging.k8s_failure_alert_notification import (
    AlertMessageContext as _AlertMessageContext,
    select_notification_kind as _select_notification_kind,
    status_reason as _status_reason,
)
from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
    record_status,
    resource_label,
)
from k8s.failure_logging.k8s_failure_alert_state_runtime import (
    StateOwner as _StateOwner,
    load_transition_state as _load_transition_state,
    persist_transition_state as _persist_transition_state,
)
from common.values.time_helpers import utc_now_iso


@dataclass(frozen=True)
class AlertTransition:
    """Describe one logical workload-state transition.

    Python monitoring entrypoints use this request directly instead of rebuilding the sender's
    command-line arguments. The CLI converts its parsed arguments into the same request.

    Attributes:
        resource_type: Workload or logical alert kind.
        resource_name: Workload or logical alert identity.
        namespace: Namespace used in transition identity and notification rendering.
        reason: Operator-facing transition explanation.
        exit_code: Optional command-style exit code included in failure notifications.
        details_file: Optional bounded diagnostic file rendered into the notification.
        status: Current ``failing`` or ``ok`` state.
        state_file: Optional explicit file-backend destination.
        state_owner_namespace: Optional Kubernetes annotation-owner namespace.
        state_owner_resource_type: Optional Kubernetes annotation-owner kind.
        state_owner_resource_name: Optional Kubernetes annotation-owner name.

    Raises:
        ValueError: If ``status`` is not a supported transition state.
    """

    resource_type: str
    resource_name: str
    namespace: str
    reason: str = "wrapped command failed"
    exit_code: str = ""
    details_file: str = ""
    status: str = STATUS_FAILING
    state_file: str = ""
    state_owner_namespace: str = ""
    state_owner_resource_type: str = ""
    state_owner_resource_name: str = ""

    def __post_init__(self) -> None:
        """Reject unsupported states for direct Python callers."""

        if self.status not in {STATUS_FAILING, STATUS_OK}:
            raise ValueError(f"unsupported alert transition status: {self.status}")


def _parse_args(argv: list[str] | None = None) -> AlertTransition:
    """Parse the target workload and failure details for one alert.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Typed target, status, state destination, and failure details.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource_type")
    parser.add_argument("resource_name")
    parser.add_argument("namespace")
    parser.add_argument("--reason", default="wrapped command failed")
    parser.add_argument("--exit-code", default="")
    parser.add_argument("--details-file", default="")
    parser.add_argument(
        "--status",
        choices=[STATUS_FAILING, STATUS_OK],
        default=STATUS_FAILING,
    )
    parser.add_argument("--state-file", default="")
    parser.add_argument("--state-owner-namespace", default="")
    parser.add_argument("--state-owner-resource-type", default="")
    parser.add_argument("--state-owner-resource-name", default="")
    return AlertTransition(**vars(parser.parse_args(argv)))


def _env_flag(name: str, *, default: bool) -> bool:
    """Return a boolean environment flag with common false spellings.

    Args:
        name: Environment variable name.
        default: Value used when the variable is absent.

    Returns:
        Parsed boolean flag.
    """

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"", "0", "false", "no", "off"}


def observed_at() -> str:
    """Return the alert observation time in a date-bearing UTC format.

    Returns:
        Configured observation override or the current UTC timestamp.
    """

    override = os.environ.get("FAILURE_ALERT_OBSERVED_AT", "").strip()
    if override:
        return override
    return utc_now_iso(timespec="seconds")


def _configured_audit_settings() -> _audit.AlertDeliveryAuditSettings | None:
    """Return audit transport settings and enforce notification-owner configuration."""

    settings = _audit.AlertDeliveryAuditSettings.from_environment()
    if settings is None and _env_flag("FAILURE_ALERT_AUDIT_REQUIRED", default=False):
        raise ValueError("FAILURE_ALERT_AUDIT_URL and FAILURE_ALERT_AUDIT_TOKEN are required")
    return settings


def _flush_delivery_audit_outbox(
    state: dict[str, Any],
    settings: _audit.AlertDeliveryAuditSettings | None,
) -> bool:
    """Retry SMTP-accepted audit records before evaluating another transition."""

    pending = _audit.pending_deliveries(state)
    if not pending:
        return False
    if settings is None:
        raise ValueError("Pending alert delivery audits require configured audit transport")
    for record in pending:
        _audit.record_delivery(settings, record)
        _audit.acknowledge_delivery(state, str(record["deliveryId"]))
    return True


def prepare_delivery_audit(
    state: dict[str, Any], state_owner: _StateOwner
) -> _audit.AlertDeliveryAuditSettings | None:
    """Return the audit transport after it confirms each accepted record still queued.

    Args:
        state: Loaded transition state that holds the delivery audit outbox.
        state_owner: Persistence owner that receives the state after the outbox flush.

    Returns:
        The configured audit transport, or ``None`` when no audit is configured.

    Raises:
        ValueError: If the audit transport is required or needed for the queue but missing.
    """

    settings = _configured_audit_settings()
    if _flush_delivery_audit_outbox(state, settings):
        _persist_transition_state(state_owner, state)
    return settings


def email_skip_reason() -> str | None:
    """Return why this process must not send SMTP mail, or ``None`` when it may."""

    if not _env_flag("FAILURE_ALERT_NOTIFICATIONS_ENABLED", default=True):
        return "SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled."
    missing = _smtp.missing_required_environment()
    return "SMTP alerting skipped; missing env: " + ", ".join(missing) if missing else None


def send_transition(transition: AlertTransition) -> int:
    """Persist and optionally notify one structured workload transition.

    Args:
        transition: Logical alert identity, state, diagnostics, and persistence owner.

    Returns:
        Zero after updating transition state, including soft-skipped delivery.
    """

    state, state_owner = _load_transition_state(
        backend=os.environ.get("FAILURE_ALERT_STATE_BACKEND", "file"),
        namespace=transition.namespace,
        resource_type=transition.resource_type,
        resource_name=transition.resource_name,
        explicit_file_path=transition.state_file,
        state_owner_namespace=transition.state_owner_namespace,
        state_owner_resource_type=transition.state_owner_resource_type,
        state_owner_resource_name=transition.state_owner_resource_name,
    )
    _notify_webhook(
        _message_context(
            transition, reason=_status_reason(transition.status, transition.reason)
        ),
        state=state,
        state_owner=state_owner,
        send_recovery_alerts=_env_flag("SEND_RECOVERY_ALERTS", default=False),
    )
    audit_settings = prepare_delivery_audit(state, state_owner)
    previous = previous_status(
        state,
        namespace=transition.namespace,
        resource_type=transition.resource_type,
        resource_name=transition.resource_name,
    )
    reason = _status_reason(transition.status, transition.reason)
    notification_kind = _select_notification_kind(
        transition.status,
        previous,
        send_recovery_alerts=_env_flag("SEND_RECOVERY_ALERTS", default=False),
    )

    skipped = _delivery_skip_reason(
        transition,
        previous=previous,
        notification_kind=notification_kind,
    )
    if skipped is not None:
        print(skipped, file=sys.stderr)
    elif notification_kind:
        if audit_settings is None:
            raise ValueError(
                "FAILURE_ALERT_AUDIT_URL and FAILURE_ALERT_AUDIT_TOKEN are required "
                "before SMTP delivery"
            )
        recipient = _deliver_alert(
            _message_context(transition, reason=reason),
            notification_kind=notification_kind,
            audit_settings=audit_settings,
            state=state,
            state_owner=state_owner,
        )
        label = "Recovery" if notification_kind == "recovery" else "Failure"
        print(f"{label} alert sent to {recipient}.", file=sys.stderr)
        return 0

    record_status(
        state,
        namespace=transition.namespace,
        resource_type=transition.resource_type,
        resource_name=transition.resource_name,
        status=transition.status,
        exit_code=transition.exit_code,
        reason=reason,
    )
    _persist_transition_state(state_owner, state)
    return 0


def _delivery_skip_reason(
    transition: AlertTransition,
    *,
    previous: str,
    notification_kind: str | None,
) -> str | None:
    """Return why this transition is not delivered, or ``None`` when it should be.

    Args:
        transition: Logical alert identity and current state.
        previous: Last recorded status for the same identity.
        notification_kind: Selected notification, or ``None`` when none applies.

    Returns:
        An operator-facing explanation, or ``None`` when delivery should proceed.
    """

    if notification_kind:
        return email_skip_reason()
    if transition.status == STATUS_FAILING:
        label = resource_label(
            transition.namespace,
            transition.resource_type,
            transition.resource_name,
        )
        return f"Failure alert suppressed; {label} is already failing."
    if previous == STATUS_FAILING:
        return "Recovery alert skipped; SEND_RECOVERY_ALERTS is not enabled."
    return None


def _message_context(transition: AlertTransition, *, reason: str) -> _AlertMessageContext:
    """Project one transition into the shared message and audit-record context.

    Args:
        transition: Logical alert identity, state, and diagnostics.
        reason: Status-appropriate reason resolved for this transition.

    Returns:
        The rendered identity, timing, process, and subject values used by delivery.
    """

    return _AlertMessageContext(
        namespace=transition.namespace,
        resource_type=transition.resource_type,
        resource_name=transition.resource_name,
        status=transition.status,
        reason=reason,
        exit_code=transition.exit_code,
        details_file=transition.details_file,
        observed_at=observed_at(),
        pod_name=os.environ.get("POD_NAME", "unknown"),
        subject_prefix=os.environ.get(
            "ALERT_EMAIL_SUBJECT_PREFIX",
            f"[{transition.namespace}]",
        ),
    )


def main(argv: list[str] | None = None) -> int:
    """Parse the stable shell CLI and dispatch its structured transition.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Zero after updating transition state, including soft-skipped delivery.
    """

    return send_transition(_parse_args(argv))


__all__ = [
    "AlertTransition",
    "email_skip_reason",
    "main",
    "observed_at",
    "prepare_delivery_audit",
    "send_transition",
]


if __name__ == "__main__":
    raise SystemExit(main())
