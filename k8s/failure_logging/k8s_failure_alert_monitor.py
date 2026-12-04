"""Helpers for Python alert monitors that send transitions through the shared sender.

The ChirpStack watchdog, the ChirpStack dead-man check, the external cluster monitor, and the
Prometheus alert bridge use these helpers. They parse the explicit delivery-validation flag,
set a local file-backed alert environment, attach JSON diagnostics, and send an isolated
failure and recovery pair. Transition policy stays in
:mod:`k8s.failure_logging.send_k8s_failure_alert`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import replace
import json
import os
import tempfile

from k8s.failure_logging.k8s_failure_alert_state import STATUS_FAILING, STATUS_OK
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition, send_transition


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
            isolated_transitions = (
                (replace(failure_transition, state_file=state_file), failure_details),
                (replace(recovery_transition, state_file=state_file), recovery_details),
            )
            return max(
                send_transition_with_json_details(transition, details)
                if details is not None
                else send_transition(transition)
                for transition, details in isolated_transitions
            )
    finally:
        for name, value in previous_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


__all__ = [
    "configure_file_alert_environment",
    "delivery_validation_requested",
    "send_transition_with_json_details",
    "send_delivery_validation_pair",
]
