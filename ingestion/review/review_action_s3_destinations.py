"""Destination-state decisions for review-action S3 copy execution.

The S3 execution runtime owns side effects. This module keeps the pure matching rules that
decide whether an existing destination object can be reused, treated as an already-completed
move, or reported as a conflict.
"""

from __future__ import annotations

from typing import Any, Mapping, cast

from storage.s3.s3_object_metadata import normalize_s3_etag


def operation_size(operation: Mapping[str, object]) -> int | None:
    """Return the expected object size recorded in an approval operation.

    Args:
        operation: Approval operation payload from a sorting approval manifest.

    Returns:
        Parsed object size, or ``None`` when the operation did not record a usable size.
    """

    value = operation.get("size")
    if value in (None, ""):
        return None
    try:
        return int(cast(Any, value))
    except (TypeError, ValueError):
        return None


def destination_matches_source(
    source_payload: Mapping[str, object],
    destination_payload: Mapping[str, object],
    *,
    expected_etag: str,
    allow_destination_multipart_etag: bool = False,
) -> bool:
    """Return whether an existing destination looks like the approved source copy.

    Args:
        source_payload: Source object metadata returned by an S3 head request.
        destination_payload: Destination object metadata returned by an S3 head request.
        expected_etag: ETag recorded on the approved operation.
        allow_destination_multipart_etag: Accept a same-size destination whose ETag changed
            to multipart form during the copy just executed by this process.

    Returns:
        ``True`` when size and available ETag evidence are compatible with a completed copy.
    """

    source_size = _content_length(source_payload, -1)
    destination_size = _content_length(destination_payload, -2)
    if source_size != destination_size:
        return False
    source_etag = normalize_s3_etag(source_payload.get("ETag"))
    destination_etag = normalize_s3_etag(destination_payload.get("ETag"))
    if _is_multipart_etag(expected_etag or source_etag):
        return True
    if allow_destination_multipart_etag and _is_multipart_etag(destination_etag):
        return True
    if expected_etag and destination_etag and destination_etag != expected_etag:
        return False
    if source_etag and destination_etag and source_etag != destination_etag:
        return False
    return True


def existing_destination_copy_state(
    source_payload: Mapping[str, object] | None,
    destination_payload: Mapping[str, object],
    *,
    expected_etag: str,
    expected_size: int | None,
    allow_size_only_destination: bool,
) -> dict[str, object] | None:
    """Return safe reuse state for an existing destination object.

    Args:
        source_payload: Source head metadata, or ``None`` when it was already moved.
        destination_payload: Existing destination head metadata.
        expected_etag: ETag recorded on the approved operation.
        expected_size: Size recorded on the approved operation, when present.
        allow_size_only_destination: Whether duplicate-source moves accept size-only matches.

    Returns:
        Copy execution state when safe; otherwise ``None`` so the caller reports a conflict.
    """

    source_present = source_payload is not None
    if source_payload is None:
        if _destination_matches_expected(
            destination_payload,
            expected_etag=expected_etag,
            expected_size=expected_size,
        ):
            return {"destination_state": "already_copied", "source_present": source_present}
    elif destination_matches_source(
        source_payload,
        destination_payload,
        expected_etag=expected_etag,
    ):
        return {"destination_state": "already_copied", "source_present": source_present}
    if allow_size_only_destination and _destination_size_matches(
        destination_payload,
        expected_size=expected_size,
    ):
        return {
            "destination_state": "existing_same_size_destination",
            "source_present": source_present,
        }
    return None


def _destination_matches_expected(
    destination_payload: Mapping[str, object],
    *,
    expected_etag: str,
    expected_size: int | None,
) -> bool:
    """Return whether a destination matches operation metadata without a source head."""

    if expected_size is not None:
        destination_size = _content_length(destination_payload, -1)
        if destination_size != expected_size:
            return False
    if expected_etag:
        destination_etag = normalize_s3_etag(destination_payload.get("ETag"))
        if _is_multipart_etag(expected_etag) and expected_size is not None:
            return True
        if _is_multipart_etag(destination_etag) and expected_size is not None:
            return True
        if destination_etag != expected_etag:
            return False
    return bool(expected_etag or expected_size is not None)


def _destination_size_matches(
    destination_payload: Mapping[str, object],
    *,
    expected_size: int | None,
) -> bool:
    """Return whether a destination matches the expected operation size."""

    if expected_size is None:
        return False
    return _content_length(destination_payload, -1) == expected_size


def _content_length(payload: Mapping[str, object], missing: int) -> int:
    """Retain integer zero while preserving existing invalid-value conversion behavior."""

    value = payload.get("ContentLength")
    if type(value) is int:
        return value
    return int(cast(Any, value or missing))


def _is_multipart_etag(value: str) -> bool:
    """Return whether an ETag has S3 multipart form with a part-count suffix."""

    head, separator, tail = normalize_s3_etag(value).rpartition("-")
    return bool(head and separator and tail.isdigit())


__all__ = [
    "destination_matches_source",
    "existing_destination_copy_state",
    "operation_size",
]
