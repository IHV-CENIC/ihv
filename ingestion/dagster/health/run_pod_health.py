"""Classify Dagster run-pod health from Kubernetes pod and event payloads.

The companion :mod:`ingestion/dagster/health/check_run_pods.sh` wrapper owns in-cluster
kubeconfig setup, bounded ``kubectl`` retries, and temporary payload files.
:mod:`ingestion.dagster.health.run_pod_freshness` owns preflight schedule and token decisions;
this module owns deterministic pod/event analysis. The colocated
``run_pod_health_cli.py`` command owns payload loading and rendering.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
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
    "context canceled",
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
        return datetime.fromisoformat(value)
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
    metadata_value = pod.get("metadata")
    metadata = metadata_value if isinstance(metadata_value, Mapping) else {}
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
    metadata_value = pod.get("metadata")
    metadata = metadata_value if isinstance(metadata_value, Mapping) else {}
    return str(metadata.get("name") or "unknown")


def event_timestamp(event: Mapping[str, Any]) -> str:
    """Return the best sortable timestamp from a Kubernetes event.

    Args:
        event: Kubernetes Event JSON object.

    Returns:
        Timestamp text in source priority order, or an empty string.
    """
    series_value = event.get("series")
    series = series_value if isinstance(series_value, Mapping) else {}
    metadata_value = event.get("metadata")
    metadata = metadata_value if isinstance(metadata_value, Mapping) else {}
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
    metadata_value = pod.get("metadata")
    metadata = metadata_value if isinstance(metadata_value, Mapping) else {}
    name = str(metadata.get("name") or "")
    uid = str(metadata.get("uid") or "")
    matches: list[Mapping[str, Any]] = []
    for event in events:
        involved_value = event.get("involvedObject")
        involved = involved_value if isinstance(involved_value, Mapping) else {}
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
    status_value = pod.get("status")
    status = status_value if isinstance(status_value, Mapping) else {}
    problems: list[str] = []
    statuses: list[Mapping[str, Any]] = []
    for key in ("initContainerStatuses", "containerStatuses"):
        value = status.get(key)
        if isinstance(value, list):
            statuses.extend(item for item in value if isinstance(item, Mapping))
    for container in statuses:
        state_value = container.get("state")
        state = state_value if isinstance(state_value, Mapping) else {}
        waiting_value = state.get("waiting")
        waiting = waiting_value if isinstance(waiting_value, Mapping) else None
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
    status_value = pod.get("status")
    status = status_value if isinstance(status_value, Mapping) else {}
    phase = str(status.get("phase") or "")
    if phase == "Unknown":
        return f"pod/{pod_name(pod)} phase=Unknown"
    if phase != "Pending":
        return None
    age_seconds = pod_age_seconds(pod, now)
    if age_seconds < max_pending_seconds:
        return None
    spec = pod.get("spec")
    node = str(spec.get("nodeName") or "") if isinstance(spec, Mapping) else ""
    condition = unscheduled_condition(status)
    if condition is None:
        if node:
            # A bound Pod is past scheduling, so a FailedScheduling event of it is stale.
            events = [event for event in events if event.get("reason") != "FailedScheduling"]
        event = latest_warning_event(pod, events)
        if event is None:
            if not node:
                return None
            reason, message = "StartupPending", ""
        else:
            reason, message = event
            if transient_image_pull_message(message):
                return None
    else:
        reason, message = condition
    detail = f"pod/{pod_name(pod)} phase=Pending age_seconds={age_seconds} reason={reason}"
    if node:
        detail = f"{detail} node={node}"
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
        metadata_value = pod.get("metadata")
        metadata = metadata_value if isinstance(metadata_value, Mapping) else {}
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


__all__ = ["health_problems"]
