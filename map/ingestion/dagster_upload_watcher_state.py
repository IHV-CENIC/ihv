"""Own durable upload-watcher cursor decoding and pure state transitions."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Mapping, Protocol


class _SnapshotState(Protocol):
    """Describe the settled-upload identity consumed by the state machine."""

    fingerprint: str


@dataclass(frozen=True)
class MediaQueueCounts:
    """Split pending media work by generic-worker and GPU-STT requirements.

    Attributes:
        worker_jobs: Jobs requiring the generic field-capture worker.
        stt_jobs: Audio or video jobs that also require the STT Deployment.
    """

    worker_jobs: int
    stt_jobs: int


@dataclass(frozen=True)
class ScaleDecision:
    """Record only Deployment replica changes required during one evaluation.

    Attributes:
        worker_replicas: New generic-worker target, or ``None`` when unchanged.
        stt_replicas: New STT target, or ``None`` when unchanged.
    """

    worker_replicas: int | None
    stt_replicas: int | None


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
    snapshot: _SnapshotState,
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
    "MediaQueueCounts",
    "ScaleDecision",
    "UploadWatcherState",
    "next_watcher_state",
]
