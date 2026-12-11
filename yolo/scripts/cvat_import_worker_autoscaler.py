#!/usr/bin/env python3
"""Scale the CVAT import worker from Redis queue and active-job state.

The standard Redis-list autoscaler sees an RQ job only while it is queued. Once a worker
dequeues a long-running import, the list becomes empty even though terminating the worker would
abandon the job. CVAT 2.77.0 and later also retry a failed import from ``rq:scheduled:import``.
Only a running import worker's scheduler moves that retry back to the queue. This
controller therefore treats ``rq:queue:import``, ``rq:wip:import``, and
``rq:scheduled:import`` as demand and scales the singular worker down only after two idle
samples.
"""

from __future__ import annotations

import json
import os
import socket
import time
from typing import Any

from common.protocols.redis_protocol import redis_scalar_command
from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient


def desired_replicas(*, queued: int, active: int, scheduled: int) -> int:
    """Return one replica while an import is queued, active, or waiting to retry.

    Args:
        queued: Number of jobs waiting in the RQ import list.
        active: Number of jobs in the RQ import started-job registry.
        scheduled: Number of retries waiting in the RQ import scheduled-job registry.

    Returns:
        ``1`` when work exists and ``0`` when all three counts are empty.

    Raises:
        ValueError: If any queue count is negative.
    """

    if queued < 0 or active < 0 or scheduled < 0:
        raise ValueError("RQ queue counts cannot be negative")
    return int(queued > 0 or active > 0 or scheduled > 0)


def _queue_counts() -> tuple[int, int, int]:
    """Read queued, active, and scheduled import counts from Redis over RESP."""

    queue_key = os.environ.get("CVAT_IMPORT_QUEUE_KEY", "rq:queue:import")
    active_key = os.environ.get("CVAT_IMPORT_ACTIVE_KEY", "rq:wip:import")
    scheduled_key = os.environ.get("CVAT_IMPORT_SCHEDULED_KEY", "rq:scheduled:import")
    address = (
        os.environ["CVAT_REDIS_INMEM_HOST"],
        int(os.environ.get("CVAT_REDIS_INMEM_PORT", "6379")),
    )
    with socket.create_connection(address, timeout=5) as connection:
        connection.settimeout(5)
        with connection.makefile("rwb") as stream:
            redis_scalar_command(stream, "AUTH", os.environ["CVAT_REDIS_INMEM_PASSWORD"])
            queued = redis_scalar_command(stream, "LLEN", queue_key)
            active = redis_scalar_command(stream, "ZCARD", active_key)
            scheduled = redis_scalar_command(stream, "ZCARD", scheduled_key)
    return int(queued), int(active), int(scheduled)


def replica_count_from_scale(scale: dict[str, Any]) -> int:
    """Read replicas from a Scale response, treating its omitted zero as zero."""

    return int(scale.get("spec", {}).get("replicas", 0))


def _scale_request(
    client: KubernetesServiceAccountClient,
    *,
    method: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call the Deployment scale subresource in the CronJob's namespace.

    Args:
        client: Service-account client of the autoscaler Pod.
        method: ``GET`` to read the scale, or ``PATCH`` with ``payload`` to change it.
        payload: Optional merge-patch document.

    Returns:
        The decoded Scale object.

    Raises:
        KeyError: If ``POD_NAMESPACE`` is unset. The CronJob sets it from the Pod metadata.
        KubernetesApiError: If the Kubernetes API rejects the request.
    """

    namespace = os.environ["POD_NAMESPACE"]
    deployment = os.environ.get(
        "CVAT_IMPORT_DEPLOYMENT",
        "cvat-backend-worker-import",
    )
    return client.request(
        f"/apis/apps/v1/namespaces/{namespace}/deployments/{deployment}/scale",
        method=method,
        payload=payload,
        content_type="application/merge-patch+json",
        timeout=15,
    )


def main() -> int:
    """Reconcile the import worker replica count and emit credential-free evidence."""

    queued, active, scheduled = _queue_counts()
    desired = desired_replicas(queued=queued, active=active, scheduled=scheduled)

    # Close the dequeue-to-started-registry race before scaling down. A scale-up
    # needs no delay because leaving a queued import waiting is the only risk.
    if desired == 0:
        time.sleep(float(os.environ.get("CVAT_IMPORT_IDLE_CONFIRM_SECONDS", "5")))
        queued, active, scheduled = _queue_counts()
        desired = desired_replicas(queued=queued, active=active, scheduled=scheduled)

    client = KubernetesServiceAccountClient.from_environment()
    scale = _scale_request(client, method="GET")
    current = replica_count_from_scale(scale)
    changed = current != desired
    if changed:
        _scale_request(client, method="PATCH", payload={"spec": {"replicas": desired}})

    print(
        json.dumps(
            {
                "active": active,
                "changed": changed,
                "from_replicas": current,
                "queued": queued,
                "scheduled": scheduled,
                "to_replicas": desired,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
