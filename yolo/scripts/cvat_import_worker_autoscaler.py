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
import ssl
import time
import urllib.request
from pathlib import Path
from typing import Any

from common.protocols.redis_protocol import redis_scalar_command


SERVICE_ACCOUNT_ROOT = Path("/var/run/secrets/kubernetes.io/serviceaccount")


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


def _scale_request(*, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Call the namespace-local Deployment scale subresource."""

    namespace = (
        os.environ.get("POD_NAMESPACE")
        or (SERVICE_ACCOUNT_ROOT / "namespace").read_text(encoding="utf-8").strip()
    )
    deployment = os.environ.get(
        "CVAT_IMPORT_DEPLOYMENT",
        "cvat-backend-worker-import",
    )
    host = os.environ["KUBERNETES_SERVICE_HOST"]
    port = os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443")
    url = (
        f"https://{host}:{port}/apis/apps/v1/namespaces/{namespace}/"
        f"deployments/{deployment}/scale"
    )
    token = (SERVICE_ACCOUNT_ROOT / "token").read_text(encoding="utf-8").strip()
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/merge-patch+json",
        },
    )
    context = ssl.create_default_context(cafile=str(SERVICE_ACCOUNT_ROOT / "ca.crt"))
    # Python 3.14 enables OpenSSL's strict X.509 verification, but the current
    # Nautilus cluster CA omits Authority Key Identifier. Retain CA and hostname
    # verification while allowing that legacy CA shape.
    strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
    context.verify_flags &= ~strict_flag
    with urllib.request.urlopen(request, context=context, timeout=15) as response:
        return json.load(response)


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

    scale = _scale_request(method="GET")
    current = replica_count_from_scale(scale)
    changed = current != desired
    if changed:
        _scale_request(method="PATCH", payload={"spec": {"replicas": desired}})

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
