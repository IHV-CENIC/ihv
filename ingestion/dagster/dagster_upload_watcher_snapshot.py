"""Build bounded, settled S3 ready-marker snapshots for the upload watcher.

The Dagster adapter provides time and the S3 client, while separate settings and state owners
define configuration and durable cursor transitions. Keeping snapshot transport here makes the
S3 listing contract independently testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
from typing import Any, Mapping, Protocol

from common.values.text_values import nonempty_string_or_none as _optional_text


class S3ListClient(Protocol):
    """Describe the bounded S3 listing operation used to build upload snapshots."""

    def list_objects_v2(
        self, *, Bucket: str, Prefix: str, MaxKeys: int, ContinuationToken: str = ""
    ) -> Mapping[str, Any]:
        """Return one S3 ListObjectsV2 response."""


class _SnapshotSettings(Protocol):
    """Describe the watcher settings that define one bounded S3 snapshot.

    Attributes:
        bucket: S3 bucket containing immutable ready markers.
        prefix: Marker prefix included in the scan.
        max_objects: Maximum settled objects allowed before the scan fails closed.
        settle_seconds: Minimum object age required for inclusion.
    """

    @property
    def bucket(self) -> str:
        """Return the configured bucket."""
        ...

    @property
    def prefix(self) -> str:
        """Return the configured prefix."""
        ...

    @property
    def max_objects(self) -> int:
        """Return the maximum object count."""
        ...

    @property
    def settle_seconds(self) -> int:
        """Return the settling interval in seconds."""
        ...


@dataclass(frozen=True, order=True)
class _UploadObject:
    """Represent one settled S3 object used to build a stable snapshot fingerprint.

    Attributes:
        key: Full S3 key identifying the ready marker.
        etag: Optional S3 object ETag, normalized to an empty string when absent.
        size: Object size in bytes.
        last_modified_epoch: Object modification time as a UTC epoch.
    """

    key: str
    etag: str
    size: int
    last_modified_epoch: int


@dataclass(frozen=True)
class UploadSnapshot:
    """Represent the deterministic identity of one settled ready-marker scan.

    Attributes:
        fingerprint: Content-sensitive SHA-256 digest of settled marker identity.
        object_count: Number of settled non-directory objects included in the digest.
    """

    fingerprint: str
    object_count: int


def stable_upload_snapshot(
    client: S3ListClient,
    settings: _SnapshotSettings,
    *,
    now_epoch: int,
) -> UploadSnapshot:
    """List settled upload objects and return their bounded, content-sensitive snapshot.

    The scan fails closed when the prefix exceeds ``max_objects`` rather than treating a
    partial lexical listing as a complete upload state.

    Args:
        client: S3-compatible client used only for paginated object listings.
        settings: Settings that select the marker prefix, settle window, and object bound.
        now_epoch: Current UTC epoch used to determine whether objects have settled.

    Returns:
        Stable fingerprint and object count for all settled non-directory objects.

    Raises:
        RuntimeError: If the configured bound cannot represent the complete marker prefix.
    """

    objects: list[_UploadObject] = []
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


def _upload_object(payload: Mapping[str, Any]) -> _UploadObject | None:
    """Convert one S3 listing payload to a fingerprintable object or skip directories.

    Args:
        payload: One raw entry from an S3 ListObjectsV2 ``Contents`` response.

    Returns:
        Normalized object identity, or ``None`` for blank and directory keys.

    Raises:
        ValueError: If a non-directory object's modification time is invalid.
    """

    key = _optional_text(payload.get("Key"))
    if key is None or key.endswith("/"):
        return None
    return _UploadObject(
        key=key,
        etag=_optional_text(payload.get("ETag")) or "",
        size=int(payload.get("Size") or 0),
        last_modified_epoch=_last_modified_epoch(payload.get("LastModified")),
    )


def _last_modified_epoch(value: Any) -> int:
    """Normalize one S3 last-modified value to a UTC epoch.

    Args:
        value: Datetime or numeric timestamp supplied by an S3 listing entry.

    Returns:
        Whole-second UTC epoch value.

    Raises:
        ValueError: If the listing does not provide a timestamp-compatible value.
    """

    if isinstance(value, datetime):
        timestamp = value.replace(tzinfo=UTC) if value.tzinfo is None else value
        return int(timestamp.timestamp())
    if isinstance(value, (int, float)):
        return int(value)
    raise ValueError("S3 object LastModified must be a timestamp")


def _required_text(value: Any) -> str:
    """Return required pagination text or fail closed for an incomplete listing.

    Args:
        value: Raw continuation token supplied by an S3 listing response.

    Returns:
        Nonempty continuation token text.

    Raises:
        RuntimeError: If a truncated listing omits its continuation token.
    """

    text = _optional_text(value)
    if text is None:
        raise RuntimeError("truncated S3 listing omitted NextContinuationToken")
    return text


__all__ = ["S3ListClient", "UploadSnapshot", "stable_upload_snapshot"]
