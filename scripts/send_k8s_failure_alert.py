#!/usr/bin/env python3
"""Send SMTP alerts for wrapped Kubernetes job failures.

The failure-logging wrappers call this helper after a child command exits nonzero. SMTP
configuration comes from environment variables, usually populated by the
``jhub-hub-restart-email`` Secret. Missing alert configuration is treated as a skip so jobs
without the Secret keep their original failure behavior.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.message import EmailMessage
import os
from pathlib import Path
import sys
from typing import Any

from scripts import k8s_failure_alert_smtp as _smtp
from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    load_state,
    previous_status,
    record_status,
    resource_label,
    state_file_path,
    write_state,
)
from scripts.k8s_failure_alert_state_kubernetes import (
    KUBERNETES_ANNOTATION_BACKEND,
    KubernetesAnnotationStateStore,
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the target workload and failure details for one alert.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Parsed target, status, state path, and failure details.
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
    return parser.parse_args(argv)


def _details_text(path_value: str) -> str:
    """Return a short details block from an optional captured stderr file.

    Args:
        path_value: Optional captured-stderr path.

    Returns:
        Tail-bounded details or an explanation that no usable file exists.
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


def _reason_text(args: argparse.Namespace) -> str:
    """Return a status-appropriate reason string.

    Args:
        args: Parsed status and caller-supplied reason.

    Returns:
        Failure reason or the canonical default recovery reason.
    """

    if args.status == STATUS_OK and args.reason == "wrapped command failed":
        return "wrapped command succeeded"
    return args.reason


def _observed_at() -> str:
    """Return the alert observation time in a date-bearing UTC format.

    Returns:
        Configured observation override or the current UTC timestamp.
    """

    override = os.environ.get("FAILURE_ALERT_OBSERVED_AT", "").strip()
    if override:
        return override
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _notification_kind(args: argparse.Namespace, previous_status: str) -> str:
    """Return the notification kind required for this status transition.

    Args:
        args: Parsed current workload status.
        previous_status: Last persisted workload status.

    Returns:
        ``failure``, ``recovery``, or an empty string when delivery is suppressed.
    """

    if args.status == STATUS_FAILING:
        return "" if previous_status == STATUS_FAILING else "failure"
    if previous_status == STATUS_FAILING and _env_flag("SEND_RECOVERY_ALERTS", default=False):
        return "recovery"
    return ""


def _load_transition_state(
    args: argparse.Namespace,
) -> tuple[dict[str, Any], Path | KubernetesAnnotationStateStore]:
    """Load transition state from the configured persistence backend.

    Args:
        args: Parsed stable workload identity and optional state-file override.

    Returns:
        Mutable state and the direct owner that must persist it.

    Raises:
        ValueError: If the configured Kubernetes backend lacks valid workload identity.
        OSError: If projected Kubernetes credentials cannot be read.
        RuntimeError: If Kubernetes rejects the state read.
    """

    backend = os.environ.get("FAILURE_ALERT_STATE_BACKEND", "file").strip()
    if backend == KUBERNETES_ANNOTATION_BACKEND:
        store = KubernetesAnnotationStateStore.from_environment(
            namespace=args.namespace,
            resource_type=args.resource_type,
            resource_name=args.resource_name,
        )
        return store.load(), store
    if backend not in {"", "file"}:
        raise ValueError(f"Unsupported FAILURE_ALERT_STATE_BACKEND: {backend}")
    path = state_file_path(args.state_file)
    return load_state(path), path


def _write_transition_state(
    owner: Path | KubernetesAnnotationStateStore,
    state: dict[str, Any],
) -> None:
    """Persist transition state through its selected direct owner.

    Args:
        owner: Local path or Kubernetes annotation store selected during loading.
        state: Updated alert state document.
    """

    if isinstance(owner, Path):
        write_state(owner, state)
    else:
        owner.write(state)


def _build_message(
    args: argparse.Namespace,
    notification_kind: str,
    smtp_settings: _smtp.SmtpSettings,
) -> EmailMessage:
    """Build the SMTP message for one status transition.

    Args:
        args: Parsed workload status and failure details.
        notification_kind: Either ``failure`` or ``recovery``.
        smtp_settings: Validated sender and recipient envelope settings.

    Returns:
        Complete alert message ready for SMTP delivery.
    """

    prefix = os.environ.get("ALERT_EMAIL_SUBJECT_PREFIX", f"[{args.namespace}]")
    label = resource_label(args.namespace, args.resource_type, args.resource_name)
    exit_code = f" exit {args.exit_code}" if args.exit_code else ""
    if notification_kind == "recovery":
        subject = f"{prefix} {label} recovered"
        details = "The wrapped command completed successfully."
    else:
        subject = f"{prefix} {label} failed{exit_code}"
        details = _details_text(args.details_file)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_settings.from_address
    message["To"] = smtp_settings.to_address
    message.set_content(
        "\n".join(
            [
                f"Namespace: {args.namespace}",
                f"Target: {label}",
                f"Status: {args.status}",
                f"Observed at: {_observed_at()}",
                f"Exit code: {args.exit_code or 'unknown'}",
                f"Pod: {os.environ.get('POD_NAME', 'unknown')}",
                "",
                _reason_text(args),
                "",
                details,
            ]
        )
    )
    return message


def main(argv: list[str] | None = None) -> int:
    """Send transition-based alerts when SMTP configuration is available.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Zero after updating transition state, including soft-skipped delivery.
    """

    args = _parse_args(argv)
    state, state_owner = _load_transition_state(args)
    previous = previous_status(
        state,
        namespace=args.namespace,
        resource_type=args.resource_type,
        resource_name=args.resource_name,
    )
    notification_kind = _notification_kind(args, previous)

    if notification_kind:
        missing = _smtp.missing_required_environment()
        if missing:
            print(
                "SMTP alerting skipped; missing env: " + ", ".join(missing),
                file=sys.stderr,
            )
        else:
            smtp_settings = _smtp.SmtpSettings.from_env()
            _smtp.send_message(
                _build_message(args, notification_kind, smtp_settings),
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
    elif args.status == STATUS_FAILING:
        print(
            "Failure alert suppressed; "
            f"{resource_label(args.namespace, args.resource_type, args.resource_name)} "
            "is already failing.",
            file=sys.stderr,
        )
    elif previous == STATUS_FAILING:
        print(
            "Recovery alert skipped; SEND_RECOVERY_ALERTS is not enabled.",
            file=sys.stderr,
        )

    record_status(
        state,
        namespace=args.namespace,
        resource_type=args.resource_type,
        resource_name=args.resource_name,
        status=args.status,
        exit_code=args.exit_code,
        reason=_reason_text(args),
    )
    _write_transition_state(state_owner, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
