"""Own durable media-queue inspection and Kubernetes scaling for the upload watcher.

The watcher state machine consumes these typed values without importing Postgres or Kubernetes.
The Dagster adapter supplies this module's client only when a replica change is required.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any, Mapping, Protocol

_FIELD_CAPTURE_WORKER_DEPLOYMENT = "map-field-capture-media-worker"
_FIELD_CAPTURE_STT_DEPLOYMENT = "map-field-capture-stt"


class DeploymentScaleClient(Protocol):
    """Describe the Kubernetes scale-subresource call the watcher is allowed to make."""

    def patch_namespaced_deployment_scale(
        self,
        name: str,
        namespace: str,
        body: Mapping[str, Any],
    ) -> Any:
        """Patch a Deployment's desired replica count through its scale subresource."""


@dataclass(frozen=True)
class MediaQueueCounts:
    """Split pending field-capture jobs by generic-worker and GPU-STT requirements."""

    worker_jobs: int
    stt_jobs: int


@dataclass(frozen=True)
class ScaleDecision:
    """Record only Deployment replica changes required during one sensor evaluation."""

    worker_replicas: int | None
    stt_replicas: int | None


def read_media_queue_counts() -> MediaQueueCounts:
    """Read durable pending-work counts from the field-capture Postgres queue.

    Returns:
        Counts used to decide generic-worker and GPU-STT replica targets.

    Raises:
        KeyError: If a required Postgres environment setting is absent.
    """

    import psycopg2

    with psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=10,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE job.status IN ('queued', 'running')),
                    COUNT(*) FILTER (
                        WHERE job.status IN ('queued', 'running')
                          AND media.media_kind IN ('audio', 'video')
                    )
                FROM gis.field_capture_media_jobs AS job
                JOIN gis.field_capture_media AS media ON media.media_id = job.media_id
                """
            )
            worker_jobs, stt_jobs = cursor.fetchone()
    return MediaQueueCounts(worker_jobs=int(worker_jobs), stt_jobs=int(stt_jobs))


def apply_scale_decision(
    client: DeploymentScaleClient,
    decision: ScaleDecision,
    *,
    namespace: str,
) -> None:
    """Apply only required field-capture replica changes through Kubernetes' scale API.

    Args:
        client: Kubernetes AppsV1-compatible scale client.
        decision: Idempotent desired-replica changes from the watcher state machine.
        namespace: Namespace that owns both allowed Deployments.
    """

    for deployment_name, replicas in (
        (_FIELD_CAPTURE_WORKER_DEPLOYMENT, decision.worker_replicas),
        (_FIELD_CAPTURE_STT_DEPLOYMENT, decision.stt_replicas),
    ):
        if replicas is None:
            continue
        client.patch_namespaced_deployment_scale(
            deployment_name,
            namespace,
            body={"spec": {"replicas": replicas}},
        )


__all__ = [
    "DeploymentScaleClient",
    "MediaQueueCounts",
    "ScaleDecision",
    "apply_scale_decision",
    "read_media_queue_counts",
]
