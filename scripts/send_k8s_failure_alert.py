#!/usr/bin/env python3
"""Orchestrate transition-based SMTP alerts for wrapped Kubernetes job failures.

The failure-logging wrappers call this helper after a child command exits nonzero. SMTP
configuration comes from environment variables, usually populated by the
``jhub-hub-restart-email`` Secret. Missing alert configuration is treated as a skip so jobs
without the Secret keep their original failure behavior. Notification selection and message
composition belong to :mod:`scripts.k8s_failure_alert_notification`; persistence-backend
selection belongs to :mod:`scripts.k8s_failure_alert_state_runtime`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
import json
import os
import sys
import tempfile
from typing import Any

from scripts import k8s_failure_alert_audit as _audit
from scripts import k8s_failure_alert_smtp as _smtp
from scripts.k8s_failure_alert_notification import (
    AlertMessageContext as _AlertMessageContext,
    build_message as _build_message,
    select_notification_kind as _select_notification_kind,
    status_reason as _status_reason,
)
from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
    record_status,
    resource_label,
)
from scripts.k8s_failure_alert_state_runtime import (
    load_transition_state as _load_transition_state,
    persist_transition_state as _persist_transition_state,
)
from scripts.time_helpers import utc_now_iso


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


def configure_file_alert_environment(
    *,
    notifications_enabled: bool,
    pod_name: str,
    subject_prefix: str,
) -> None:
    """Configure the shared sender for a local file-backed monitor.

    File-backed monitors always persist recovery transitions. Notification delivery is an
    explicit monitor policy, while a caller-supplied process identity or subject prefix keeps
    precedence over these local defaults.

    Args:
        notifications_enabled: Whether transition messages may be delivered through SMTP.
        pod_name: Default local process identity rendered in messages.
        subject_prefix: Default email subject prefix for the monitor.
    """

    os.environ["FAILURE_ALERT_STATE_BACKEND"] = "file"
    os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] = "1" if notifications_enabled else "0"
    os.environ["SEND_RECOVERY_ALERTS"] = "1"
    os.environ.setdefault("POD_NAME", pod_name)
    os.environ.setdefault("ALERT_EMAIL_SUBJECT_PREFIX", subject_prefix)


def delivery_validation_requested(
    argv: Sequence[str] | None = None,
    *,
    description: str | None,
    option: str,
    help_text: str,
) -> bool:
    """Parse one monitor's explicit failure/recovery delivery-validation action.

    Alert monitors retain their established flag spelling and operator-facing help while the
    shared alert owner supplies their common dependency-free one-flag command interface.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.
        description: Monitor-specific parser description, normally its module docstring.
        option: Existing long-option spelling that requests delivery validation.
        help_text: Existing operator-facing explanation for the validation action.

    Returns:
        Whether the caller should run its intentional failure/recovery delivery validation.

    Raises:
        SystemExit: If arguments are invalid or command help is requested.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        option,
        action="store_true",
        dest="validate_delivery",
        help=help_text,
    )
    return bool(parser.parse_args(argv).validate_delivery)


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


def _observed_at() -> str:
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
    audit_settings = _configured_audit_settings()
    if _flush_delivery_audit_outbox(state, audit_settings):
        _persist_transition_state(state_owner, state)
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

    notifications_enabled = _env_flag(
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED",
        default=True,
    )
    if notification_kind and not notifications_enabled:
        print(
            "SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled.",
            file=sys.stderr,
        )
    elif notification_kind:
        missing = _smtp.missing_required_environment()
        if missing:
            print(
                "SMTP alerting skipped; missing env: " + ", ".join(missing),
                file=sys.stderr,
            )
        else:
            if audit_settings is None:
                raise ValueError(
                    "FAILURE_ALERT_AUDIT_URL and FAILURE_ALERT_AUDIT_TOKEN are required "
                    "before SMTP delivery"
                )
            smtp_settings = _smtp.SmtpSettings.from_env()
            observed_at = _observed_at()
            pod_name = os.environ.get("POD_NAME", "unknown")
            message = _build_message(
                _AlertMessageContext(
                    namespace=transition.namespace,
                    resource_type=transition.resource_type,
                    resource_name=transition.resource_name,
                    status=transition.status,
                    reason=reason,
                    exit_code=transition.exit_code,
                    details_file=transition.details_file,
                    observed_at=observed_at,
                    pod_name=pod_name,
                    subject_prefix=os.environ.get(
                        "ALERT_EMAIL_SUBJECT_PREFIX",
                        f"[{transition.namespace}]",
                    ),
                ),
                notification_kind,
                smtp_settings,
            )
            audit_record = _audit.new_delivery_record(
                namespace=transition.namespace,
                resource_type=transition.resource_type,
                resource_name=transition.resource_name,
                status=transition.status,
                notification_kind=notification_kind,
                reason=reason,
                observed_at=observed_at,
                sender=smtp_settings.from_address,
                recipient=smtp_settings.to_address,
                subject=str(message["Subject"]),
                pod_name=pod_name,
            )
            message["Message-ID"] = str(audit_record["messageId"])
            _audit.record_delivery(audit_settings, audit_record)
            _smtp.send_message(message, smtp_settings)
            record_status(
                state,
                namespace=transition.namespace,
                resource_type=transition.resource_type,
                resource_name=transition.resource_name,
                status=transition.status,
                exit_code=transition.exit_code,
                reason=reason,
            )
            audit_record = _audit.smtp_accepted_record(audit_record)
            _audit.enqueue_delivery(state, audit_record)
            _persist_transition_state(state_owner, state)
            _audit.record_delivery(audit_settings, audit_record)
            _audit.acknowledge_delivery(state, str(audit_record["deliveryId"]))
            _persist_transition_state(state_owner, state)
            if notification_kind == "recovery":
                print(
                    f"Recovery alert sent to {smtp_settings.to_address}.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"Failure alert sent to {smtp_settings.to_address}.",
                    file=sys.stderr,
                )
            return 0
    elif transition.status == STATUS_FAILING:
        label = resource_label(
            transition.namespace,
            transition.resource_type,
            transition.resource_name,
        )
        print(
            f"Failure alert suppressed; {label} is already failing.",
            file=sys.stderr,
        )
    elif previous == STATUS_FAILING:
        print(
            "Recovery alert skipped; SEND_RECOVERY_ALERTS is not enabled.",
            file=sys.stderr,
        )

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


def send_transition_with_json_details(
    transition: AlertTransition,
    details: Mapping[str, object],
) -> int:
    """Send one transition with a temporary formatted JSON diagnostic file.

    Args:
        transition: Alert request whose ``details_file`` is replaced for this dispatch.
        details: JSON-serializable diagnostic mapping to attach to the notification.

    Returns:
        The shared transition sender's exit code.
    """

    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as details_file:
        json.dump(details, details_file, indent=2, sort_keys=True)
        details_file.write("\n")
        details_file.flush()
        return send_transition(replace(transition, details_file=details_file.name))


def send_delivery_validation_pair(
    failure_transition: AlertTransition,
    recovery_transition: AlertTransition,
    *,
    failure_details: Mapping[str, object] | None = None,
    recovery_details: Mapping[str, object] | None = None,
) -> int:
    """Send one isolated intentional failure/recovery delivery-validation pair.

    Validation must never read or mutate production transition state. The shared owner forces
    a temporary file backend, enables both notifications, and restores every overridden process
    setting after dispatch. Callers retain their logical identity, reasons, exit codes, and
    optional JSON diagnostics.

    Args:
        failure_transition: Intentional failing transition to deliver first.
        recovery_transition: Matching intentional recovery transition to deliver second.
        failure_details: Optional JSON diagnostics attached to the failure message.
        recovery_details: Optional JSON diagnostics attached to the recovery message.

    Returns:
        The greater exit status returned by the failure and recovery dispatches.

    Raises:
        ValueError: If the transitions are not ordered as failing then recovered.
    """

    if failure_transition.status != STATUS_FAILING:
        raise ValueError("delivery validation must begin with a failing transition")
    if recovery_transition.status != STATUS_OK:
        raise ValueError("delivery validation must end with an OK transition")

    environment_overrides = {
        "FAILURE_ALERT_STATE_BACKEND": "file",
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1",
        "SEND_RECOVERY_ALERTS": "1",
    }
    previous_environment = {name: os.environ.get(name) for name in environment_overrides}
    os.environ.update(environment_overrides)
    try:
        with tempfile.TemporaryDirectory(
            prefix="ihv-alert-delivery-validation-"
        ) as state_directory:
            state_file = os.path.join(state_directory, "state.json")
            isolated_failure = replace(failure_transition, state_file=state_file)
            isolated_recovery = replace(recovery_transition, state_file=state_file)
            failure_exit_code = (
                send_transition_with_json_details(isolated_failure, failure_details)
                if failure_details is not None
                else send_transition(isolated_failure)
            )
            recovery_exit_code = (
                send_transition_with_json_details(isolated_recovery, recovery_details)
                if recovery_details is not None
                else send_transition(isolated_recovery)
            )
            return max(failure_exit_code, recovery_exit_code)
    finally:
        for name, value in previous_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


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
    "configure_file_alert_environment",
    "delivery_validation_requested",
    "main",
    "send_delivery_validation_pair",
    "send_transition",
    "send_transition_with_json_details",
]


if __name__ == "__main__":
    raise SystemExit(main())
