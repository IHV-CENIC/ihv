"""Detect stalled image pulls from Pod status and events without changing workloads."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

from common.values.image_pull import IMAGE_PULL_WAITING_REASONS, transient_image_pull_message
from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.images.pull_budget import image_pull_budget_seconds


@dataclass(frozen=True)
class Stall:
    """One container of a Pending Pod whose image pull stalled.

    Attributes:
        namespace: Namespace of the Pod.
        pod: Name of the Pod.
        container: Name of the container, or of the init container.
        image: Image reference of the container, as the Pod spec writes it.
        node: Node of the Pod, or an empty text before scheduling.
        signal: ``verdict`` or ``budget``.
        detail: The waiting message, or the seconds of the pull and its budget.
        pulling_since: Time of the first ``Pulling`` event of the image, when events keep it.
    """

    namespace: str
    pod: str
    container: str
    image: str
    node: str
    signal: str
    detail: str
    pulling_since: str = ""


def optional_time(value: Any) -> datetime | None:
    """Return an aware time from an RFC 3339 text, or ``None``."""
    if not value:
        return None
    try:
        return parse_aware_rfc3339_utc(str(value))
    except ValueError:
        return None


def _event_time(event: Mapping[str, Any], key: str) -> datetime | None:
    """Return the first or last time of an event, with the fallbacks of newer events."""
    return (
        optional_time(event.get(key))
        or optional_time(event.get("eventTime"))
        or optional_time((event.get("metadata") or {}).get("creationTimestamp"))
    )


def _pull_events(
    events: Sequence[Mapping[str, Any]], image: str
) -> tuple[datetime | None, str]:
    """Return the pending start and newest failure. Listing order breaks time ties."""
    quoted = f'"{image}"'
    started = pulled = None
    failed_at = datetime.min.replace(tzinfo=timezone.utc)
    failure = ""
    for event in events:
        message = str(event.get("message") or "")
        if quoted not in message:
            continue
        reason = event.get("reason")
        if reason == "Pulling":
            first = _event_time(event, "firstTimestamp")
            if first and (started is None or first < started):
                started = first
        elif reason == "Pulled":
            last = _event_time(event, "lastTimestamp")
            if last and (pulled is None or last > pulled):
                pulled = last
        elif reason in {"Failed", "BackOff"}:
            stamp = _event_time(event, "lastTimestamp") or datetime.min.replace(
                tzinfo=timezone.utc
            )
            if stamp >= failed_at:
                failed_at, failure = stamp, message
    if started and pulled and pulled >= started:
        started = None
    return started, failure


def find_stalls(
    pod: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    sizes: Mapping[str, int],
    now: datetime,
) -> list[Stall]:
    """Return the stalled containers of one Pod, init containers first.

    A Pod that is not Pending, or that is being deleted, has no stall.
    """
    status = pod.get("status") or {}
    metadata = pod.get("metadata") or {}
    if status.get("phase") != "Pending" or metadata.get("deletionTimestamp"):
        return []
    spec = pod.get("spec") or {}
    images = {
        container["name"]: container.get("image", "")
        for container in (spec.get("initContainers") or []) + (spec.get("containers") or [])
    }
    statuses = (status.get("initContainerStatuses") or []) + (
        status.get("containerStatuses") or []
    )
    stalls: list[Stall] = []
    for container_status in statuses:
        waiting = (container_status.get("state") or {}).get("waiting")
        if not waiting:
            continue
        name = container_status.get("name", "")
        image = images.get(name) or container_status.get("image", "")
        reason = str(waiting.get("reason") or "")
        since, failure = _pull_events(events, image)
        base = Stall(
            namespace=str(metadata.get("namespace", "")),
            pod=str(metadata.get("name", "")),
            container=name,
            image=image,
            node=str(spec.get("nodeName") or ""),
            signal="",
            detail="",
            pulling_since=since.isoformat() if since else "",
        )
        if reason in IMAGE_PULL_WAITING_REASONS:
            message = str(waiting.get("message") or "")
            message = (
                message if transient_image_pull_message(message) else (failure or message)
            )
            if transient_image_pull_message(message):
                stalls.append(replace(base, signal="verdict", detail=f"{reason}: {message}"))
            continue
        if since is None:
            continue
        elapsed = int((now - since).total_seconds())
        budget = image_pull_budget_seconds(image, sizes)
        if elapsed > budget:
            stalls.append(
                replace(
                    base, signal="budget", detail=f"pulling for {elapsed} s, budget {budget} s"
                )
            )
    return stalls
