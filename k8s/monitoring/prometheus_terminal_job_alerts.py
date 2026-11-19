"""Confirm terminal Job failures and retain their durable notification identity."""

from __future__ import annotations

import re
from typing import Any

from k8s.monitoring.prometheus_failure_capture import failure_target
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


def confirm_failures(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bind terminal failures to the current native Job UID."""
    confirmed = []
    client = None
    jobs: dict[tuple[str, str], dict[str, Any]] = {}
    for alert in alerts:
        labels = alert.get("labels", {})
        target = failure_target(alert)
        if labels.get("alertname") != "IHVBatchJobFailed":
            confirmed.append(alert)
            continue
        if target is None:
            continue
        namespace, name = target
        if target not in jobs:
            if client is None:
                client = KubernetesServiceAccountClient.from_environment()
            try:
                jobs[target] = client.request(
                    f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}"
                )
            except KubernetesApiError as error:
                if error.status_code != 404:
                    raise
                jobs[target] = {}
        job = jobs[target]
        if not job:
            continue
        metadata = job.get("metadata", {})
        uid = metadata.get("uid", "")
        if (
            metadata.get("namespace") != namespace
            or metadata.get("name") != name
            or not isinstance(uid, str)
            or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", uid)
        ):
            raise ValueError("Terminal Job response has an invalid identity")
        if any(
            condition.get("type") == "Failed" and condition.get("status") == "True"
            for condition in job.get("status", {}).get("conditions", [])
        ):
            confirmed.append({**alert, "labels": {**labels, "job_uid": uid}})
    return confirmed


def is_terminal_failure(resource_name: str) -> bool:
    """Retain terminal failure acknowledgments when their metric disappears."""
    return resource_name.startswith("IHVBatchJobFailed[")
