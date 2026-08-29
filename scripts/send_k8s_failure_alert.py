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
from dataclasses import dataclass
from datetime import datetime, timezone
import os
import sys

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


def _observed_at() -> str:
    """Return the alert observation time in a date-bearing UTC format.

    Returns:
        Configured observation override or the current UTC timestamp.
    """

    override = os.environ.get("FAILURE_ALERT_OBSERVED_AT", "").strip()
    if override:
        return override
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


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
            smtp_settings = _smtp.SmtpSettings.from_env()
            _smtp.send_message(
                _build_message(
                    _AlertMessageContext(
                        namespace=transition.namespace,
                        resource_type=transition.resource_type,
                        resource_name=transition.resource_name,
                        status=transition.status,
                        reason=reason,
                        exit_code=transition.exit_code,
                        details_file=transition.details_file,
                        observed_at=_observed_at(),
                        pod_name=os.environ.get("POD_NAME", "unknown"),
                        subject_prefix=os.environ.get(
                            "ALERT_EMAIL_SUBJECT_PREFIX",
                            f"[{transition.namespace}]",
                        ),
                    ),
                    notification_kind,
                    smtp_settings,
                ),
                smtp_settings,
            )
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


def main(argv: list[str] | None = None) -> int:
    """Parse the stable shell CLI and dispatch its structured transition.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Zero after updating transition state, including soft-skipped delivery.
    """

    return send_transition(_parse_args(argv))


__all__ = ["AlertTransition", "main", "send_transition"]


if __name__ == "__main__":
    raise SystemExit(main())
