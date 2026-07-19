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
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path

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


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the target workload and failure details for one alert."""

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


def _missing_required_env() -> list[str]:
    """Return missing SMTP variables required to send an alert."""

    required = [
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_SECURITY",
        "SMTP_FROM",
        "ALERT_EMAIL_TO",
    ]
    return [name for name in required if not os.environ.get(name)]


def _details_text(path_value: str) -> str:
    """Return a short details block from an optional captured stderr file."""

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
    """Return a boolean environment flag with common false spellings."""

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"", "0", "false", "no", "off"}


def _reason_text(args: argparse.Namespace) -> str:
    """Return a status-appropriate reason string."""

    if args.status == STATUS_OK and args.reason == "wrapped command failed":
        return "wrapped command succeeded"
    return args.reason


def _observed_at() -> str:
    """Return the alert observation time in a date-bearing UTC format."""

    override = os.environ.get("FAILURE_ALERT_OBSERVED_AT", "").strip()
    if override:
        return override
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _notification_kind(args: argparse.Namespace, previous_status: str) -> str:
    """Return the notification kind required for this status transition."""

    if args.status == STATUS_FAILING:
        return "" if previous_status == STATUS_FAILING else "failure"
    if previous_status == STATUS_FAILING and _env_flag("SEND_RECOVERY_ALERTS", default=False):
        return "recovery"
    return ""


def _build_message(args: argparse.Namespace, notification_kind: str) -> EmailMessage:
    """Build the SMTP message for one status transition."""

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
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = os.environ["ALERT_EMAIL_TO"]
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


def _send_message(message: EmailMessage) -> None:
    """Send one message using the configured SMTP security mode."""

    host = os.environ["SMTP_HOST"]
    port = int(os.environ["SMTP_PORT"])
    security = os.environ["SMTP_SECURITY"].lower()
    username = os.environ.get("SMTP_USERNAME", "")
    password = os.environ.get("SMTP_PASSWORD", "")
    timeout = int(os.environ.get("SMTP_TIMEOUT_SECONDS", "30"))
    if bool(username) != bool(password):
        raise ValueError("SMTP_USERNAME and SMTP_PASSWORD must both be set or both be empty")

    if security == "ssl":
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, timeout=timeout, context=context) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=timeout) as smtp:
        smtp.ehlo()
        if security == "starttls":
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
        elif security != "none":
            raise ValueError(f"Unsupported SMTP_SECURITY value: {security}")
        if username:
            smtp.login(username, password)
        smtp.send_message(message)


def main(argv: list[str] | None = None) -> int:
    """Send transition-based alerts when SMTP configuration is available."""

    args = _parse_args(argv)
    state_path = state_file_path(args.state_file)
    state = load_state(state_path)
    previous = previous_status(
        state,
        namespace=args.namespace,
        resource_type=args.resource_type,
        resource_name=args.resource_name,
    )
    notification_kind = _notification_kind(args, previous)

    if notification_kind:
        missing = _missing_required_env()
        if missing:
            print(
                "SMTP alerting skipped; missing env: " + ", ".join(missing),
                file=sys.stderr,
            )
        else:
            _send_message(_build_message(args, notification_kind))
            if notification_kind == "recovery":
                print(
                    f"Recovery alert sent to {os.environ['ALERT_EMAIL_TO']}.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"Failure alert sent to {os.environ['ALERT_EMAIL_TO']}.",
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
    write_state(state_path, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
