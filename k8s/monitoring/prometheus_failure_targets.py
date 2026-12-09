"""Select owned batch failures and project native Job-controller rejections into alerts.

The alert bridge, the capture queue, and the archive helper share this selection, so each
one accepts the same Splat batch Jobs in the same namespace.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Any

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.monitoring.prometheus_alert_contract import alert_series_key
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


CONTROLLER_EVENT_ALERT = "IHVBatchJobControllerRejection"
ALERTS = frozenset(
    {
        "IHVBatchJobFailed",
        "IHVBatchJobDisappeared",
        "IHVBatchJobNoPod",
        CONTROLLER_EVENT_ALERT,
    }
)
JOB_NAME_PATTERN = re.compile(r"[a-z0-9](?:[-a-z0-9]{0,251}[a-z0-9])?")
UID_PATTERN = re.compile(r"[A-Za-z0-9-]{1,128}")
SPLAT_JOB_PREFIXES = ("video-splat-", "colmap-sfm-", "train-3dgs-", "export-splat-")
_CONTROLLER_PAGE_SIZE = 64


def failure_target(alert: Mapping[str, Any]) -> tuple[str, str] | None:
    """Select an owned Splat batch failure without accepting arbitrary API targets."""
    labels = alert.get("labels", {})
    if not isinstance(labels, Mapping):
        return None
    name = labels.get("job_name", "")
    if (
        labels.get("namespace") != "ihv-cenic"
        or labels.get("alertname") not in ALERTS
        or labels.get("team") != "ihv"
        or not isinstance(name, str)
        or not name.startswith(SPLAT_JOB_PREFIXES)
        or not JOB_NAME_PATTERN.fullmatch(name)
    ):
        return None
    return "ihv-cenic", name


def controller_event_alert(event: object) -> dict[str, Any] | None:
    """Project one owned FailedCreate event into an archive-only observation."""
    if not isinstance(event, dict) or event.get("reason") != "FailedCreate":
        return None
    metadata, job = event.get("metadata"), event.get("involvedObject")
    if not isinstance(metadata, dict) or not isinstance(job, dict):
        return None
    source = event.get("source")
    controller = event.get("reportingComponent") or (
        source.get("component") if isinstance(source, dict) else None
    )
    event_uid, job_uid = metadata.get("uid"), job.get("uid")
    created = metadata.get("creationTimestamp")
    if (
        controller != "job-controller"
        or metadata.get("namespace") != "ihv-cenic"
        or job.get("namespace") != "ihv-cenic"
        or job.get("kind") != "Job"
        or not isinstance(event_uid, str)
        or not UID_PATTERN.fullmatch(event_uid)
        or not isinstance(job_uid, str)
        or not UID_PATTERN.fullmatch(job_uid)
        or not isinstance(created, str)
    ):
        return None
    try:
        started = parse_aware_rfc3339_utc(created).isoformat()
    except ValueError:
        return None
    alert = {
        "labels": {
            "alertname": CONTROLLER_EVENT_ALERT,
            "namespace": "ihv-cenic",
            "team": "ihv",
            "job_name": job.get("name"),
            "job_uid": job_uid,
            "event_uid": event_uid,
        },
        "activeAt": started,
        "native_event": {
            **event,
            "metadata": {
                key: metadata[key]
                for key in ("name", "namespace", "uid", "creationTimestamp", "resourceVersion")
                if key in metadata
            },
        },
    }
    return alert if failure_target(alert) is not None else None


@dataclass(frozen=True)
class ControllerEventPage:
    """One bounded native Event API page and its continuation."""

    alerts: Mapping[tuple[str, str], dict[str, Any]]
    cursor: str = ""
    following: str = ""


def controller_failure_alerts(
    client: KubernetesServiceAccountClient | None = None, *, cursor: str = ""
) -> ControllerEventPage:
    """Read one page of native Splat Pod creation rejections."""
    client = (
        client if client is not None else KubernetesServiceAccountClient.from_environment()
    )
    path = "/api/v1/namespaces/ihv-cenic/events"
    query = {
        "fieldSelector": "involvedObject.kind=Job,reason=FailedCreate",
        "limit": str(_CONTROLLER_PAGE_SIZE),
    }
    if cursor:
        query["continue"] = cursor
    try:
        payload = client.request(path, query=query, timeout=5)
    except KubernetesApiError as error:
        if error.status_code != 410 or not cursor:
            raise
        cursor = ""
        payload = client.request(
            path,
            query={key: value for key, value in query.items() if key != "continue"},
            timeout=5,
        )
    if (
        not isinstance(payload, dict)
        or not isinstance(items := payload.get("items"), list)
        or not isinstance(metadata := payload.get("metadata", {}), dict)
        or not isinstance(following := metadata.get("continue", ""), str)
    ):
        raise ValueError("Invalid Kubernetes controller event page")
    alerts = {
        alert_series_key(alert): alert
        for item in items
        if (alert := controller_event_alert(item)) is not None
    }
    return ControllerEventPage(alerts, cursor, following)


__all__ = [
    "ALERTS",
    "CONTROLLER_EVENT_ALERT",
    "JOB_NAME_PATTERN",
    "SPLAT_JOB_PREFIXES",
    "UID_PATTERN",
    "ControllerEventPage",
    "controller_event_alert",
    "controller_failure_alerts",
    "failure_target",
]
