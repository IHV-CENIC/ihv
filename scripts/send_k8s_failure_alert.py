#!/usr/bin/env python3
"""Send SMTP alerts for wrapped Kubernetes job failures.

The failure-logging wrappers call this helper after a child command exits nonzero. SMTP
configuration comes from environment variables, usually populated by the
``jhub-hub-restart-email`` Secret. Missing alert configuration is treated as a skip so jobs
without the Secret keep their original failure behavior.
"""

from __future__ import annotations

import argparse
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the target workload and failure details for one alert."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource_type")
    parser.add_argument("resource_name")
    parser.add_argument("namespace")
    parser.add_argument("--reason", default="wrapped command failed")
    parser.add_argument("--exit-code", default="")
    parser.add_argument("--details-file", default="")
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


def _build_message(args: argparse.Namespace) -> EmailMessage:
    """Build the SMTP message for one failed wrapped command."""

    prefix = os.environ.get("ALERT_EMAIL_SUBJECT_PREFIX", f"[{args.namespace}]")
    exit_code = f" exit {args.exit_code}" if args.exit_code else ""
    message = EmailMessage()
    message["Subject"] = (
        f"{prefix} {args.resource_type}/{args.resource_name} failed{exit_code}"
    )
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = os.environ["ALERT_EMAIL_TO"]
    message.set_content(
        "\n".join(
            [
                f"Namespace: {args.namespace}",
                f"Target: {args.resource_type}/{args.resource_name}",
                f"Exit code: {args.exit_code or 'unknown'}",
                f"Pod: {os.environ.get('POD_NAME', 'unknown')}",
                "",
                args.reason,
                "",
                _details_text(args.details_file),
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
    """Send one failure alert when SMTP configuration is available."""

    args = _parse_args(argv)
    missing = _missing_required_env()
    if missing:
        print(
            "SMTP alerting skipped; missing env: " + ", ".join(missing),
            file=sys.stderr,
        )
        return 0
    _send_message(_build_message(args))
    print(f"Failure alert sent to {os.environ['ALERT_EMAIL_TO']}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
