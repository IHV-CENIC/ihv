"""Own the framework-free upload snapshot and durable state-machine contracts.

The Dagster adapter supplies daemon time, S3, and Kubernetes clients. This module keeps the
bounded snapshot and durable cursor behavior independently testable without importing Dagster.
Postgres queue access and Kubernetes scaling live in ``dagster_upload_watcher_scaling``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from typing import Any, Mapping, Protocol
from urllib.parse import urlparse

from map.ingestion.dagster_upload_watcher_scaling import (
    MediaQueueCounts,
    ScaleDecision,
)

_DEFAULT_MAX_OBJECTS = 5_000
_DEFAULT_SETTLE_SECONDS = 90
_DEFAULT_POLL_SECONDS = 15
_DEFAULT_COOLDOWN_SECONDS = 300
_DEFAULT_READY_MARKER_URI = "s3://ihv-cenic/IHV_UPLOAD/_watch/"


class S3ListClient(Protocol):
    """Describe the bounded S3 listing operation used to build upload snapshots."""

    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]:
        """Return one S3 ListObjectsV2 response."""


@dataclass(frozen=True)
class UploadWatcherSettings:
    """Keep the bounded upload and queue-scaling configuration owned by the daemon.

    Attributes:
        bucket: S3 bucket containing immutable ready markers.
        prefix: Marker prefix scanned by the watcher.
        max_objects: Maximum settled markers accepted in one complete scan.
        settle_seconds: Minimum marker age before the watcher treats it as complete.
        poll_seconds: Dagster sensor interval.
        cooldown_seconds: Queue-idle time before both workers scale to zero.
        namespace: Namespace containing the two field-capture Deployments.
    """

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
        """Load the marker and queue-scaling contract from daemon configuration.

        Args:
            environ: Optional environment mapping for deterministic tests. The process
                environment is used when omitted.

        Returns:
            Validated deployment settings for one watcher instance.

        Raises:
            ValueError: If the marker URI or a bounded integer setting is invalid.
        """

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
    """Represent one stable S3 upload with only durable identity fields."""

    key: str
    etag: str
    size: int
    last_modified_epoch: int


@dataclass(frozen=True)
class UploadSnapshot:
    """Represent the deterministic identity of a settled S3 upload-prefix scan."""

    fingerprint: str
    object_count: int


@dataclass(frozen=True)
class UploadWatcherState:
    """Persist upload detection and queue cooldown state in Dagster's sensor cursor."""

    upload_fingerprint: str | None = None
    idle_since_epoch: int | None = None
    worker_replicas: int | None = None
    stt_replicas: int | None = None

    @classmethod
    def from_cursor(cls, cursor: str | None) -> "UploadWatcherState":
        """Decode a cursor safely, re-arming only when an old cursor is invalid.

        Args:
            cursor: JSON payload most recently persisted by the sensor.

        Returns:
            Parsed state, or an unarmed state when the cursor is absent or malformed.
        """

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
        """Encode a stable cursor string for Dagster's persistent sensor storage.

        Returns:
            Compact, key-sorted JSON that round-trips through :meth:`from_cursor`.
        """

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

    The scan fails closed when the prefix exceeds ``max_objects`` rather than treating a
    partial lexical listing as a complete upload state.

    Args:
        client: S3-compatible client used only for paginated object listings.
        settings: Validated marker-prefix and settle-window settings.
        now_epoch: Current UTC epoch used to determine whether objects have settled.

    Returns:
        Stable fingerprint and object count for all settled non-directory objects.

    Raises:
        RuntimeError: If the configured bound cannot represent the complete marker prefix.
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

    The first observation only arms the sensor. Later settled snapshot changes request one
    idempotent production-pipeline run keyed by the new fingerprint.

    Args:
        state: Last durable cursor state.
        snapshot: Current bounded marker snapshot.
        queue_counts: Current durable media-work counts.
        now_epoch: Current UTC epoch for the idle cooldown.
        cooldown_seconds: Idle time required before scaling both Deployments to zero.

    Returns:
        Updated durable state, an idempotent scale decision, and whether uploads changed.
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


def _parse_s3_uri(uri: str) -> tuple[str, str]:
    """Return the bucket and normalized prefix from a required S3 URI.

    Raises:
        ValueError: If ``uri`` is not an ``s3://bucket/prefix`` value.
    """

    parsed = urlparse(uri)
    if parsed.scheme != "s3" or not parsed.netloc:
        raise ValueError("MAP_UPLOAD_WATCHER_URI must be an s3://bucket/prefix URI")
    return parsed.netloc, parsed.path.lstrip("/")


def _upload_object(payload: Mapping[str, Any]) -> UploadObject | None:
    """Convert one S3 listing entry to a fingerprintable object or skip directories."""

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
    """Normalize one S3 last-modified value to a UTC epoch.

    Raises:
        ValueError: If the listing does not provide a timestamp-compatible value.
    """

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
    """Read one integer setting and reject values outside its deployment-owned bound.

    Raises:
        ValueError: If the value is not an integer within the inclusive range.
    """

    raw = values.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _optional_text(value: Any) -> str | None:
    """Return nonempty stripped text, otherwise ``None``."""

    if not isinstance(value, str):
        return None
    return value.strip() or None


def _required_text(value: Any) -> str:
    """Return required listing text or fail closed on an incomplete pagination response.

    Raises:
        RuntimeError: If a truncated listing omits its continuation token.
    """

    text = _optional_text(value)
    if text is None:
        raise RuntimeError("truncated S3 listing omitted NextContinuationToken")
    return text


def _optional_nonnegative_int(value: Any) -> int | None:
    """Return a nonnegative integer cursor field or ``None`` for invalid input."""

    if not isinstance(value, int) or value < 0:
        return None
    return value


def _optional_replica_count(value: Any) -> int | None:
    """Return a binary replica cursor field or ``None`` for invalid input."""

    if not isinstance(value, int) or value not in {0, 1}:
        return None
    return value


__all__ = [
    "S3ListClient",
    "UploadObject",
    "UploadSnapshot",
    "UploadWatcherSettings",
    "UploadWatcherState",
    "next_watcher_state",
    "stable_upload_snapshot",
]
