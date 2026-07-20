"""Unified Dagster-daemon watcher for settled uploads and field-capture work.

The watcher deliberately keeps its durable state in Dagster's sensor cursor. It
arms from the first S3 ready-marker snapshot without launching historical work,
then launches the existing catalog-only production pipeline only when a settled
marker changes. In the same daemon tick it reconciles the two internal
field-capture Deployments from their durable Postgres queue, so neither concern
needs KEDA.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from typing import Any, Mapping, Protocol
from urllib.parse import urlparse

_DEFAULT_MAX_OBJECTS = 5_000
_DEFAULT_SETTLE_SECONDS = 90
_DEFAULT_POLL_SECONDS = 15
_DEFAULT_COOLDOWN_SECONDS = 300
_DEFAULT_READY_MARKER_URI = "s3://ihv-cenic/IHV_UPLOAD/_watch/"
_FIELD_CAPTURE_WORKER_DEPLOYMENT = "map-field-capture-media-worker"
_FIELD_CAPTURE_STT_DEPLOYMENT = "map-field-capture-stt"


class S3ListClient(Protocol):
    """Subset of the boto3 S3 client needed by the bounded watcher scan."""

    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]:
        """Return one S3 ListObjectsV2 response."""


class DeploymentScaleClient(Protocol):
    """Subset of Kubernetes AppsV1Api used by the watcher."""

    def patch_namespaced_deployment_scale(
        self,
        name: str,
        namespace: str,
        body: Mapping[str, Any],
    ) -> Any:
        """Patch a Deployment's desired replica count through its scale subresource."""


@dataclass(frozen=True)
class UploadWatcherSettings:
    """Bounded, deployment-owned settings for the unified daemon watcher."""

    bucket: str
    prefix: str
    max_objects: int
    settle_seconds: int
    poll_seconds: int
    cooldown_seconds: int
    namespace: str

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "UploadWatcherSettings":
        """Load the marker and queue-scaling contract from daemon configuration."""

        values = os.environ if environ is None else environ
        bucket, prefix = _parse_s3_uri(
            values.get("MAP_UPLOAD_WATCHER_URI", _DEFAULT_READY_MARKER_URI)
        )
        return cls(
            bucket=bucket,
            prefix=prefix,
            max_objects=_bounded_int(
                values,
                "MAP_UPLOAD_WATCHER_MAX_OBJECTS",
                default=_DEFAULT_MAX_OBJECTS,
                minimum=1,
                maximum=50_000,
            ),
            settle_seconds=_bounded_int(
                values,
                "MAP_UPLOAD_WATCHER_SETTLE_SECONDS",
                default=_DEFAULT_SETTLE_SECONDS,
                minimum=0,
                maximum=3_600,
            ),
            poll_seconds=_bounded_int(
                values,
                "MAP_UPLOAD_WATCHER_POLL_SECONDS",
                default=_DEFAULT_POLL_SECONDS,
                minimum=5,
                maximum=300,
            ),
            cooldown_seconds=_bounded_int(
                values,
                "MAP_UPLOAD_WATCHER_COOLDOWN_SECONDS",
                default=_DEFAULT_COOLDOWN_SECONDS,
                minimum=0,
                maximum=3_600,
            ),
            namespace=values.get("POD_NAMESPACE", "ihv-cenic").strip() or "ihv-cenic",
        )


@dataclass(frozen=True, order=True)
class UploadObject:
    """One stable S3 upload represented only by durable object identity fields."""

    key: str
    etag: str
    size: int
    last_modified_epoch: int


@dataclass(frozen=True)
class UploadSnapshot:
    """Deterministic identity of the settled portion of one S3 upload prefix."""

    fingerprint: str
    object_count: int


@dataclass(frozen=True)
class MediaQueueCounts:
    """Pending field-capture work split by generic-worker and GPU requirements."""

    worker_jobs: int
    stt_jobs: int


@dataclass(frozen=True)
class ScaleDecision:
    """Replica changes the watcher must make during this sensor evaluation."""

    worker_replicas: int | None
    stt_replicas: int | None


@dataclass(frozen=True)
class UploadWatcherState:
    """Cursor payload shared by upload detection and queue cooldown state."""

    upload_fingerprint: str | None = None
    idle_since_epoch: int | None = None
    worker_replicas: int | None = None
    stt_replicas: int | None = None

    @classmethod
    def from_cursor(cls, cursor: str | None) -> "UploadWatcherState":
        """Decode a cursor safely, re-arming only when an old cursor is invalid."""

        if not cursor:
            return cls()
        try:
            payload = json.loads(cursor)
        except json.JSONDecodeError:
            return cls()
        if not isinstance(payload, Mapping):
            return cls()
        return cls(
            upload_fingerprint=_optional_text(payload.get("upload_fingerprint")),
            idle_since_epoch=_optional_nonnegative_int(payload.get("idle_since_epoch")),
            worker_replicas=_optional_replica_count(payload.get("worker_replicas")),
            stt_replicas=_optional_replica_count(payload.get("stt_replicas")),
        )

    def to_cursor(self) -> str:
        """Encode a stable cursor string for Dagster's persistent sensor storage."""

        return json.dumps(
            {
                "idle_since_epoch": self.idle_since_epoch,
                "stt_replicas": self.stt_replicas,
                "upload_fingerprint": self.upload_fingerprint,
                "worker_replicas": self.worker_replicas,
            },
            separators=(",", ":"),
            sort_keys=True,
        )


def stable_upload_snapshot(
    client: S3ListClient,
    settings: UploadWatcherSettings,
    *,
    now_epoch: int,
) -> UploadSnapshot:
    """List settled upload objects and return their bounded, content-sensitive snapshot.

    The scan fails closed when the prefix exceeds ``max_objects`` rather than
    treating a partial lexical listing as a complete upload state.
    """

    objects: list[UploadObject] = []
    continuation_token: str | None = None
    settle_before = now_epoch - settings.settle_seconds
    while True:
        request: dict[str, Any] = {
            "Bucket": settings.bucket,
            "Prefix": settings.prefix,
        }
        if continuation_token:
            request["ContinuationToken"] = continuation_token
        response = client.list_objects_v2(**request)
        for payload in response.get("Contents", []):
            item = _upload_object(payload)
            if item is None or item.last_modified_epoch > settle_before:
                continue
            objects.append(item)
            if len(objects) > settings.max_objects:
                raise RuntimeError(
                    "MAP_UPLOAD_WATCHER_MAX_OBJECTS is too small for the upload prefix"
                )
        if not response.get("IsTruncated"):
            break
        continuation_token = _required_text(response.get("NextContinuationToken"))

    digest = sha256()
    for item in sorted(objects):
        digest.update(
            json.dumps(
                [item.key, item.etag, item.size, item.last_modified_epoch],
                separators=(",", ":"),
            ).encode("utf-8")
        )
        digest.update(b"\n")
    return UploadSnapshot(fingerprint=digest.hexdigest(), object_count=len(objects))


def next_watcher_state(
    state: UploadWatcherState,
    snapshot: UploadSnapshot,
    queue_counts: MediaQueueCounts,
    *,
    now_epoch: int,
    cooldown_seconds: int,
) -> tuple[UploadWatcherState, ScaleDecision, bool]:
    """Advance upload and queue state without making transport calls.

    The first observation only arms the sensor. Later settled snapshot changes
    request one idempotent production-pipeline run keyed by the new fingerprint.
    """

    uploads_changed = (
        state.upload_fingerprint is not None
        and snapshot.fingerprint != state.upload_fingerprint
    )
    worker_replicas = state.worker_replicas
    stt_replicas = state.stt_replicas
    idle_since_epoch: int | None = state.idle_since_epoch
    desired_worker: int | None = None
    desired_stt: int | None = None

    if queue_counts.worker_jobs > 0:
        idle_since_epoch = None
        desired_worker = 1
        desired_stt = 1 if queue_counts.stt_jobs > 0 else 0
    else:
        idle_since_epoch = idle_since_epoch if idle_since_epoch is not None else now_epoch
        if now_epoch - idle_since_epoch >= cooldown_seconds:
            desired_worker = 0
            desired_stt = 0

    if desired_worker is not None and desired_worker != worker_replicas:
        worker_replicas = desired_worker
    else:
        desired_worker = None
    if desired_stt is not None and desired_stt != stt_replicas:
        stt_replicas = desired_stt
    else:
        desired_stt = None

    return (
        UploadWatcherState(
            upload_fingerprint=snapshot.fingerprint,
            idle_since_epoch=idle_since_epoch,
            worker_replicas=worker_replicas,
            stt_replicas=stt_replicas,
        ),
        ScaleDecision(
            worker_replicas=desired_worker,
            stt_replicas=desired_stt,
        ),
        uploads_changed,
    )


def read_media_queue_counts() -> MediaQueueCounts:
    """Read durable pending-work counts from the field-capture Postgres queue."""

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
    """Apply only required replica changes through Kubernetes' scale subresource."""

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


def build_unified_upload_watcher_sensor(job: Any) -> Any:
    """Build the production-only Dagster sensor around the tested watcher core."""

    from dagster import DefaultSensorStatus, RunRequest, SkipReason, sensor

    from map.ingestion.dagster_production_run_config import (
        map_production_ingestion_run_config,
    )
    from map.ingestion.review_action_python_s3 import python_s3_client

    @sensor(
        name="map_unified_upload_watcher",
        job=job,
        default_status=DefaultSensorStatus.RUNNING,
        minimum_interval_seconds=UploadWatcherSettings.from_env().poll_seconds,
        description=(
            "Arms on the current settled upload snapshot, launches the catalog-only "
            "production pipeline for new uploads, and reconciles field-capture queue scaling."
        ),
    )
    def map_unified_upload_watcher(context: Any) -> Any:
        """Evaluate both durable sources in one bounded Dagster daemon tick."""

        settings = UploadWatcherSettings.from_env()
        now_epoch = int(datetime.now(tz=UTC).timestamp())
        snapshot = stable_upload_snapshot(
            python_s3_client(None),
            settings,
            now_epoch=now_epoch,
        )
        queue_counts = read_media_queue_counts()
        next_state, decision, uploads_changed = next_watcher_state(
            UploadWatcherState.from_cursor(context.cursor),
            snapshot,
            queue_counts,
            now_epoch=now_epoch,
            cooldown_seconds=settings.cooldown_seconds,
        )
        if decision.worker_replicas is not None or decision.stt_replicas is not None:
            apply_scale_decision(
                _in_cluster_scale_client(),
                decision,
                namespace=settings.namespace,
            )
        context.update_cursor(next_state.to_cursor())
        if uploads_changed:
            return RunRequest(
                run_key=f"settled-upload-snapshot:{snapshot.fingerprint}",
                run_config=map_production_ingestion_run_config(),
                tags={
                    "map/upload-snapshot": snapshot.fingerprint,
                    "map/upload-object-count": str(snapshot.object_count),
                    "map/watcher": "unified-upload-watcher",
                },
            )
        if next_state.upload_fingerprint == snapshot.fingerprint and context.cursor is None:
            return SkipReason(
                "Armed on "
                f"{snapshot.object_count} settled upload object(s); no historical run."
            )
        return SkipReason(
            "No settled upload change; "
            f"queue worker={queue_counts.worker_jobs}, stt={queue_counts.stt_jobs}."
        )

    return map_unified_upload_watcher


def _in_cluster_scale_client() -> DeploymentScaleClient:
    """Create the Kubernetes client only inside the daemon's in-cluster runtime."""

    from kubernetes import client, config

    config.load_incluster_config()
    return client.AppsV1Api()


def _parse_s3_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme != "s3" or not parsed.netloc:
        raise ValueError("MAP_UPLOAD_WATCHER_URI must be an s3://bucket/prefix URI")
    return parsed.netloc, parsed.path.lstrip("/")


def _upload_object(payload: Mapping[str, Any]) -> UploadObject | None:
    key = _optional_text(payload.get("Key"))
    if key is None or key.endswith("/"):
        return None
    return UploadObject(
        key=key,
        etag=_optional_text(payload.get("ETag")) or "",
        size=int(payload.get("Size") or 0),
        last_modified_epoch=_last_modified_epoch(payload.get("LastModified")),
    )


def _last_modified_epoch(value: Any) -> int:
    if isinstance(value, datetime):
        timestamp = value.replace(tzinfo=UTC) if value.tzinfo is None else value
        return int(timestamp.timestamp())
    if isinstance(value, (int, float)):
        return int(value)
    raise ValueError("S3 object LastModified must be a timestamp")


def _bounded_int(
    values: Mapping[str, str],
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw = values.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _optional_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def _required_text(value: Any) -> str:
    text = _optional_text(value)
    if text is None:
        raise RuntimeError("truncated S3 listing omitted NextContinuationToken")
    return text


def _optional_nonnegative_int(value: Any) -> int | None:
    if not isinstance(value, int) or value < 0:
        return None
    return value


def _optional_replica_count(value: Any) -> int | None:
    if not isinstance(value, int) or value not in {0, 1}:
        return None
    return value


__all__ = [
    "MediaQueueCounts",
    "ScaleDecision",
    "UploadObject",
    "UploadSnapshot",
    "UploadWatcherSettings",
    "UploadWatcherState",
    "apply_scale_decision",
    "build_unified_upload_watcher_sensor",
    "next_watcher_state",
    "read_media_queue_counts",
    "stable_upload_snapshot",
]
