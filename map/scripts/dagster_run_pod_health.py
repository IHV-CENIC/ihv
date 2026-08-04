"""Evaluate Dagster run-pod health from Kubernetes pod and event payloads.

The companion :mod:`check_dagster_run_pods.sh` wrapper owns in-cluster
kubeconfig setup, bounded ``kubectl`` retries, and temporary payload files.
:mod:`dagster_run_pod_freshness` owns preflight schedule and token decisions;
this module owns deterministic pod/event analysis and diagnostic rendering.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BAD_WAITING_REASONS = {
    "CreateContainerConfigError",
    "CreateContainerError",
    "CrashLoopBackOff",
    "ErrImagePull",
    "ImagePullBackOff",
    "InvalidImageName",
    "RunContainerError",
}
TRANSIENT_IMAGE_PULL_REASONS = {"ErrImagePull", "ImagePullBackOff"}
TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS = {
    "429 too many requests",
    "500 internal server error",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
    "connection refused",
    "connection reset",
    "context deadline exceeded",
    "dial tcp",
    "i/o timeout",
    "no route to host",
    "temporary failure",
    "tls handshake timeout",
    "unexpected eof",
}


def transient_image_pull_message(message: str) -> bool:
    """Return whether an image-pull message describes recoverable infrastructure.

    Args:
        message: Container waiting-state or Kubernetes Warning-event message.

    Returns:
        ``True`` for registry/network failures that Kubernetes can retry without an
        operator changing the pod specification.
    """
    normalized = message.casefold()
    return any(marker in normalized for marker in TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS)


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse a Kubernetes RFC3339 timestamp.

    Args:
        value: Timestamp text, normally ending in ``Z``.

    Returns:
        An aware datetime, or ``None`` for blank or malformed input.
    """
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def pod_age_seconds(pod: Mapping[str, Any], now: datetime) -> int:
    """Return pod age in seconds, or zero when creation time is unavailable.

    Args:
        pod: Kubernetes Pod JSON object.
        now: Current timestamp used for the age calculation.

    Returns:
        A non-negative whole-second age.
    """
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    created = parse_timestamp(str(metadata.get("creationTimestamp") or ""))
    if created is None:
        return 0
    return max(0, int((now - created).total_seconds()))


def pod_name(pod: Mapping[str, Any]) -> str:
    """Return a pod name suitable for diagnostic output.

    Args:
        pod: Kubernetes Pod JSON object.

    Returns:
        The metadata name, or ``"unknown"`` when unavailable.
    """
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    return str(metadata.get("name") or "unknown")


def event_timestamp(event: Mapping[str, Any]) -> str:
    """Return the best sortable timestamp from a Kubernetes event.

    Args:
        event: Kubernetes Event JSON object.

    Returns:
        Timestamp text in source priority order, or an empty string.
    """
    series = event.get("series") if isinstance(event.get("series"), Mapping) else {}
    metadata = event.get("metadata") if isinstance(event.get("metadata"), Mapping) else {}
    for value in (
        series.get("lastObservedTime"),
        event.get("eventTime"),
        event.get("lastTimestamp"),
        metadata.get("creationTimestamp"),
    ):
        if value:
            return str(value)
    return ""


def latest_warning_event(
    pod: Mapping[str, Any],
    events: list[Mapping[str, Any]],
) -> tuple[str, str] | None:
    """Return the newest Warning event associated with one pod.

    Args:
        pod: Kubernetes Pod JSON object.
        events: Candidate Kubernetes Warning events.

    Returns:
        A ``(reason, message)`` pair, or ``None`` when no event matches.
    """
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    name = str(metadata.get("name") or "")
    uid = str(metadata.get("uid") or "")
    matches: list[Mapping[str, Any]] = []
    for event in events:
        involved = (
            event.get("involvedObject")
            if isinstance(event.get("involvedObject"), Mapping)
            else {}
        )
        if involved.get("kind") != "Pod" or str(involved.get("name") or "") != name:
            continue
        event_uid = str(involved.get("uid") or "")
        if uid and event_uid and uid != event_uid:
            continue
        matches.append(event)
    if not matches:
        return None
    latest = max(matches, key=event_timestamp)
    reason = str(latest.get("reason") or "Warning")
    message = str(latest.get("message") or "").strip()
    return reason, message


def waiting_status_problems(
    pod: Mapping[str, Any],
    *,
    now: datetime,
    max_pending_seconds: int,
) -> list[str]:
    """Return reportable container waiting-state problems for one pod.

    Args:
        pod: Kubernetes Pod JSON object.
        now: Current timestamp used for grace-period checks.
        max_pending_seconds: Grace period for transient image-pull failures.

    Returns:
        Fully rendered diagnostic lines.
    """
    status = pod.get("status") if isinstance(pod.get("status"), Mapping) else {}
    problems: list[str] = []
    statuses = []
    for key in ("initContainerStatuses", "containerStatuses"):
        value = status.get(key)
        if isinstance(value, list):
            statuses.extend(item for item in value if isinstance(item, Mapping))
    for container in statuses:
        state = container.get("state") if isinstance(container.get("state"), Mapping) else {}
        waiting = state.get("waiting") if isinstance(state.get("waiting"), Mapping) else None
        if not waiting:
            continue
        reason = str(waiting.get("reason") or "")
        if reason not in BAD_WAITING_REASONS:
            continue
        if (
            reason in TRANSIENT_IMAGE_PULL_REASONS
            and pod_age_seconds(pod, now) < max_pending_seconds
        ):
            continue
        message = str(waiting.get("message") or "").strip()
        if reason in TRANSIENT_IMAGE_PULL_REASONS and transient_image_pull_message(message):
            continue
        image = str(container.get("image") or "").strip()
        detail = f"pod/{pod_name(pod)} container={container.get('name', 'unknown')}"
        detail = f"{detail} waiting={reason}"
        if image:
            detail = f"{detail} image={image}"
        if message:
            detail = f"{detail} message={message}"
        problems.append(detail)
    return problems


def unscheduled_condition(status: Mapping[str, Any]) -> tuple[str, str] | None:
    """Return the unscheduled condition reason and message.

    Args:
        status: Kubernetes Pod status object.

    Returns:
        A ``(reason, message)`` pair, or ``None`` when the pod is scheduled.
    """
    conditions = status.get("conditions")
    if not isinstance(conditions, list):
        return None
    for condition in conditions:
        if not isinstance(condition, Mapping):
            continue
        if condition.get("type") != "PodScheduled" or condition.get("status") != "False":
            continue
        reason = str(condition.get("reason") or "PodScheduled=False")
        message = str(condition.get("message") or "").strip()
        return reason, message
    return None


def pending_status_problem(
    pod: Mapping[str, Any],
    *,
    events: list[Mapping[str, Any]],
    now: datetime,
    max_pending_seconds: int,
) -> str | None:
    """Return a reportable pending or unknown pod problem.

    Args:
        pod: Kubernetes Pod JSON object.
        events: Warning events available for diagnostic enrichment.
        now: Current timestamp used for pending-age checks.
        max_pending_seconds: Pending grace period.

    Returns:
        A rendered diagnostic line, or ``None`` for a healthy/grace-period pod.
    """
    status = pod.get("status") if isinstance(pod.get("status"), Mapping) else {}
    phase = str(status.get("phase") or "")
    if phase == "Unknown":
        return f"pod/{pod_name(pod)} phase=Unknown"
    if phase != "Pending":
        return None
    age_seconds = pod_age_seconds(pod, now)
    if age_seconds < max_pending_seconds:
        return None
    condition = unscheduled_condition(status)
    if condition is None:
        event = latest_warning_event(pod, events)
        if event is None:
            return None
        else:
            reason, message = event
            if transient_image_pull_message(message):
                return None
    else:
        reason, message = condition
    detail = f"pod/{pod_name(pod)} phase=Pending age_seconds={age_seconds} reason={reason}"
    if message:
        detail = f"{detail} message={message}"
    return detail


def health_problems(
    pods: list[Mapping[str, Any]],
    *,
    events: list[Mapping[str, Any]],
    now: datetime,
    max_pending_seconds: int,
) -> list[str]:
    """Return every run-pod health problem that should fail the probe.

    Terminating pods are ignored because replacement-concurrency health Jobs may
    observe an older run pod after its deletion has already started.

    Args:
        pods: Kubernetes Pod JSON objects.
        events: Kubernetes Warning event JSON objects.
        now: Current timestamp used for age checks.
        max_pending_seconds: Pending and transient image-pull grace period.

    Returns:
        Rendered problem lines in pod/status traversal order.
    """
    problems: list[str] = []
    for pod in pods:
        metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
        if metadata.get("deletionTimestamp"):
            continue
        waiting_problems = waiting_status_problems(
            pod,
            now=now,
            max_pending_seconds=max_pending_seconds,
        )
        problems.extend(waiting_problems)
        if waiting_problems:
            continue
        pending_problem = pending_status_problem(
            pod,
            events=events,
            now=now,
            max_pending_seconds=max_pending_seconds,
        )
        if pending_problem:
            problems.append(pending_problem)
    return problems


def _mapping_items(path: Path) -> list[Mapping[str, Any]]:
    """Load object-shaped items from one Kubernetes list payload.

    Args:
        path: JSON file containing a Kubernetes list object.

    Returns:
        Object-shaped entries from ``items``; malformed entry shapes are ignored.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload.get("items") if isinstance(payload, Mapping) else []
    return [item for item in items if isinstance(item, Mapping)]


def _check(arguments: argparse.Namespace) -> int:
    """Evaluate pod and event payload files and render the probe result.

    Args:
        arguments: Parsed payload paths, pending-age bound, and timestamps.

    Returns:
        Zero when no problems are found, or one after rendering problems.
    """
    raw_now_epoch = str(arguments.now_epoch)
    if raw_now_epoch:
        now = datetime.fromtimestamp(int(raw_now_epoch), tz=timezone.utc)
    else:
        now = datetime.now(timezone.utc)
    check_timestamp = str(arguments.check_timestamp)
    if not check_timestamp:
        check_timestamp = now.isoformat().replace("+00:00", "Z")
    pods = _mapping_items(arguments.pods_path)
    events = _mapping_items(arguments.events_path)
    problems = health_problems(
        pods,
        events=events,
        now=now,
        max_pending_seconds=int(arguments.max_pending_seconds),
    )
    if problems:
        print(
            f"Dagster run pod health check found {len(problems)} issue(s) "
            f"at {check_timestamp}:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1
    print(
        f"Checked {len(pods)} Dagster run pod(s) at {check_timestamp}; "
        "no launcher pod health issues found."
    )
    return 0


def _build_argument_parser() -> argparse.ArgumentParser:
    """Build the dependency-free run-pod health command-line parser.

    Returns:
        Parser for the pod payload, event payload, age bound, and timestamps.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pods_path", type=Path)
    parser.add_argument("events_path", type=Path)
    parser.add_argument("max_pending_seconds")
    parser.add_argument("now_epoch")
    parser.add_argument("check_timestamp")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Evaluate Kubernetes pod and Warning-event payload files.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Process exit status: zero for a healthy pod set, one when health
        problems are found, and argparse's status for invalid input.
    """
    arguments = _build_argument_parser().parse_args(argv)
    return _check(arguments)


__all__ = [
    "health_problems",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
