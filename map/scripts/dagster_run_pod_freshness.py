"""Classify whether a scheduled Dagster health invocation is still trustworthy.

The companion :mod:`check_dagster_run_pods.sh` wrapper uses this dependency-free
command before Kubernetes access. Schedule age is authoritative for delayed
CronJob pods, while projected-token age provides a second guard for credentials
that are expired or too old to support an actionable health result.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path


SCHEDULED_JOB_SUFFIX = re.compile(r"-(?P<epoch_minutes>[0-9]{6,})(?:-[a-z0-9]{5})?$")


def scheduled_job_state(
    workload_name: str,
    *,
    max_age_seconds: int,
    now_epoch: int | None = None,
) -> str:
    """Classify a CronJob-owned Job or Pod name by its scheduled time.

    Kubernetes CronJob Job names end with the scheduled Unix time in minutes.
    Job-owned pod names add one random five-character suffix. Inspecting that
    controller-owned name catches obsolete pods even when Kubernetes has just
    projected a fresh token whose pod binding is already being revoked.

    Args:
        workload_name: Controller-assigned Job name or Job-owned Pod name.
        max_age_seconds: Maximum trusted age since the scheduled time.
        now_epoch: Optional Unix timestamp used instead of the current time.

    Returns:
        ``"unknown"`` when the name has no schedule suffix, ``"too-old"`` when
        its schedule exceeds the age bound, or ``"current"`` otherwise.
    """
    match = SCHEDULED_JOB_SUFFIX.search(workload_name)
    if match is None:
        return "unknown"
    scheduled_epoch = int(match.group("epoch_minutes")) * 60
    now = now_epoch if now_epoch is not None else int(time.time())
    if now - scheduled_epoch > max_age_seconds:
        return "too-old"
    return "current"


def projected_token_state(
    token_path: Path,
    *,
    max_age_seconds: int,
    now_epoch: int | None = None,
) -> str:
    """Classify a projected Kubernetes token by its JWT issue and expiry times.

    Opaque or malformed tokens remain usable because Kubernetes may provide a
    non-JWT token whose age cannot be inspected locally.

    Args:
        token_path: Projected service-account token file.
        max_age_seconds: Maximum trusted age since the token's ``iat`` claim.
        now_epoch: Optional Unix timestamp used instead of the current time.

    Returns:
        One of ``"opaque"``, ``"expired"``, ``"too-old"``, or ``"current"``.
    """
    now = now_epoch if now_epoch is not None else int(time.time())
    token = token_path.read_text(encoding="utf-8").strip()
    try:
        payload_segment = token.split(".")[1]
        payload_segment += "=" * (-len(payload_segment) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload_segment))
        issued_at = int(claims["iat"])
        expires_at = int(claims["exp"])
    except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return "opaque"
    if expires_at <= now:
        return "expired"
    if now - issued_at > max_age_seconds:
        return "too-old"
    return "current"


def _state_command(
    arguments: argparse.Namespace,
    *,
    subject: str | Path,
    classifier: Callable[..., str],
) -> int:
    """Classify and print one freshness subject for the shell wrapper.

    Args:
        arguments: Parsed age bound and optional current time.
        subject: Projected-token path or scheduled-workload name to classify.
        classifier: Token- or schedule-specific freshness policy.

    Returns:
        Zero after writing the state to standard output.
    """
    raw_now_epoch = str(arguments.now_epoch)
    state = classifier(
        subject,
        max_age_seconds=int(arguments.max_age_seconds),
        now_epoch=int(raw_now_epoch) if raw_now_epoch else None,
    )
    print(state)
    return 0


def _token_state_command(arguments: argparse.Namespace) -> int:
    """Print projected-token state for the shell wrapper.

    Args:
        arguments: Parsed token path, age bound, and optional current time.

    Returns:
        Zero after writing the state to standard output.
    """
    return _state_command(
        arguments,
        subject=arguments.token_path,
        classifier=projected_token_state,
    )


def _schedule_state_command(arguments: argparse.Namespace) -> int:
    """Print scheduled Job age state for the shell wrapper.

    Args:
        arguments: Parsed workload name, age bound, and optional current time.

    Returns:
        Zero after writing the state to standard output.
    """
    return _state_command(
        arguments,
        subject=str(arguments.workload_name),
        classifier=scheduled_job_state,
    )


def _build_argument_parser() -> argparse.ArgumentParser:
    """Build the dependency-free freshness command-line parser.

    Returns:
        Parser with ``token-state`` and ``schedule-state`` subcommands.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    token_parser = commands.add_parser(
        "token-state",
        help="classify a projected service-account token",
    )
    token_parser.add_argument("token_path", type=Path)
    token_parser.add_argument("max_age_seconds")
    token_parser.add_argument("now_epoch", nargs="?", default="")
    token_parser.set_defaults(handler=_token_state_command)

    schedule_parser = commands.add_parser(
        "schedule-state",
        help="classify a CronJob-owned Job or Pod by scheduled age",
    )
    schedule_parser.add_argument("workload_name")
    schedule_parser.add_argument("max_age_seconds")
    schedule_parser.add_argument("now_epoch", nargs="?", default="")
    schedule_parser.set_defaults(handler=_schedule_state_command)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one scheduled-workload or projected-token classification.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Process exit status, with zero for every successfully classified state.
    """
    arguments = _build_argument_parser().parse_args(argv)
    return int(arguments.handler(arguments))


__all__ = [
    "main",
    "projected_token_state",
    "scheduled_job_state",
]


if __name__ == "__main__":
    raise SystemExit(main())
