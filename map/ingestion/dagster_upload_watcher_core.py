"""Own framework-free upload watcher settings and durable state-machine contracts.

The Dagster adapter supplies daemon time, while the snapshot owner performs
bounded S3 listing. This module keeps environment settings and durable cursor
behavior independently testable without importing Dagster. Postgres queue access
and Kubernetes scaling live in
``dagster_upload_watcher_scaling``.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Mapping

from map.ingestion.dagster_upload_watcher_scaling import (
    MediaQueueCounts,
    ScaleDecision,
)
from map.ingestion.dagster_upload_watcher_snapshot import (
    UploadSnapshot as _UploadSnapshot,
)
from map.ingestion.s3_paths import parse_s3_uri as _shared_parse_s3_uri

_DEFAULT_MAX_OBJECTS = 5_000
_DEFAULT_SETTLE_SECONDS = 90
_DEFAULT_POLL_SECONDS = 15
_DEFAULT_COOLDOWN_SECONDS = 300
_DEFAULT_READY_MARKER_URI = "s3://ihv-cenic/IHV_UPLOAD/_watch/"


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
        marker_uri = values.get("MAP_UPLOAD_WATCHER_URI", _DEFAULT_READY_MARKER_URI)
        try:
            bucket, prefix = _shared_parse_s3_uri(
                marker_uri,
                preserve_trailing_slash=True,
            )
        except ValueError as exc:
            raise ValueError(
                "MAP_UPLOAD_WATCHER_URI must be an s3://bucket/prefix URI"
            ) from exc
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


@dataclass(frozen=True)
class UploadWatcherState:
    """Persist upload detection and queue cooldown state in Dagster's sensor cursor.

    Attributes:
        upload_fingerprint: Most recently observed settled marker snapshot.
        idle_since_epoch: Start of the current empty-queue interval, when known.
        worker_replicas: Last applied field-capture worker replica count.
        stt_replicas: Last applied STT Deployment replica count.
    """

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


def next_watcher_state(
    state: UploadWatcherState,
    snapshot: _UploadSnapshot,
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


def _bounded_int(
    values: Mapping[str, str],
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    """Read one integer setting and reject values outside its deployment-owned bound.

    Args:
        values: Environment-like mapping that supplies the raw setting.
        name: Environment variable name used in errors.
        default: Value used when the setting is absent.
        minimum: Inclusive minimum accepted value.
        maximum: Inclusive maximum accepted value.

    Returns:
        Validated integer setting.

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
    """Return nonempty stripped text only when a cursor field is already a string.

    Args:
        value: Raw decoded cursor field.

    Returns:
        Stripped text, or ``None`` for blanks and non-string values.
    """

    if not isinstance(value, str):
        return None
    return value.strip() or None


def _optional_nonnegative_int(value: Any) -> int | None:
    """Return a nonnegative integer cursor field or ``None`` for invalid input.

    Args:
        value: Raw decoded cursor field.

    Returns:
        Nonnegative integer value, or ``None`` when invalid.
    """

    if not isinstance(value, int) or value < 0:
        return None
    return value


def _optional_replica_count(value: Any) -> int | None:
    """Return a binary replica cursor field or ``None`` for invalid input.

    Args:
        value: Raw decoded cursor field.

    Returns:
        Zero or one, or ``None`` when the value is invalid.
    """

    if not isinstance(value, int) or value not in {0, 1}:
        return None
    return value


__all__ = [
    "UploadWatcherSettings",
    "UploadWatcherState",
    "next_watcher_state",
]
