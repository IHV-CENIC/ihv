"""Copy and inspect audited S3 versions for the recovery command.

The command owns approval, prior-version selection, report state, and per-object outcomes.
This module owns client requests, multipart cleanup, and deterministic byte-sample checks.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlencode

from storage.s3_object_metadata import normalize_s3_etag


MULTIPART_COPY_PART_BYTES = 1024 * 1024 * 1024
SAMPLE_BYTES = 64 * 1024


def error_code(exc: Exception) -> str:
    """Extract a botocore-style error code."""

    response = getattr(exc, "response", {}) or {}
    error = response.get("Error", {}) if isinstance(response, dict) else {}
    return str(error.get("Code") or "")


def is_not_found(exc: Exception) -> bool:
    """Return whether an S3 operation reports an absent live object."""

    return error_code(exc) in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}


def head_object(
    client: Any, bucket: str, key: str, version_id: str | None = None
) -> dict[str, Any] | None:
    """Read metadata for the live object or an explicitly selected version.

    Args:
        client: S3 client that performs the request.
        bucket: Bucket containing the object.
        key: Exact object key.
        version_id: Explicit version, or ``None`` to request the live object.

    Returns:
        Client metadata, or ``None`` for 404, NoSuchKey, NoSuchVersion, or NotFound.
        All other client errors propagate."""

    request: dict[str, Any] = {"Bucket": bucket, "Key": key}
    if version_id is not None:
        request["VersionId"] = version_id
    try:
        return client.head_object(**request)
    except Exception as exc:  # noqa: BLE001 - botocore is vendored by awscli
        if is_not_found(exc):
            return None
        raise


def fingerprint_matches(head: dict[str, Any], prior: dict[str, Any]) -> bool:
    """Return whether a head response matches the audited size and ETag."""

    return int(head.get("ContentLength", -1)) == int(prior["size"]) and (
        normalize_s3_etag(head.get("ETag")) == normalize_s3_etag(prior["etag"])
    )


def wait_for_live_head(
    client: Any,
    bucket: str,
    key: str,
    size: int,
    version_id: str,
) -> dict[str, Any]:
    """Poll for the expected live size and, when supplied, version ID.

    An empty ``version_id`` accepts any version with the expected ``size``. At most eight
    reads occur, with a capped delay after each unsuccessful read.

    Returns:
        The first live metadata record matching the requested identity.

    Raises:
        RuntimeError: If all eight reads fail to expose the expected size and version."""

    last: dict[str, Any] | None = None
    for attempt in range(8):
        last = head_object(client, bucket, key)
        if (
            last is not None
            and int(last.get("ContentLength", -1)) == size
            and (not version_id or str(last.get("VersionId") or "") == version_id)
        ):
            return last
        time.sleep(min(0.25 * (2**attempt), 2.0))
    raise RuntimeError(f"post-copy live head did not expose expected size/version: {last!r}")


def multipart_create_args(
    client: Any,
    bucket: str,
    key: str,
    version_id: str,
    prior_head: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Build the destination request from source metadata and version-specific tags.

    Copy maintained content headers and a detached metadata mapping from ``prior_head``.
    The client reads tags using the exact ``bucket``, ``key``, and ``version_id``.

    Returns:
        Request fields and warnings. A failed tag read adds a warning and omits tags."""

    request: dict[str, Any] = {"Bucket": bucket, "Key": key}
    copied_fields = (
        "CacheControl",
        "ContentDisposition",
        "ContentEncoding",
        "ContentLanguage",
        "ContentType",
        "Expires",
        "WebsiteRedirectLocation",
    )
    for field in copied_fields:
        if prior_head.get(field) is not None:
            request[field] = prior_head[field]
    if prior_head.get("Metadata") is not None:
        request["Metadata"] = dict(prior_head["Metadata"])

    warnings: list[str] = []
    try:
        tagging = client.get_object_tagging(Bucket=bucket, Key=key, VersionId=version_id)
        tag_set = tagging.get("TagSet") or []
        if tag_set:
            request["Tagging"] = urlencode(
                [(str(tag["Key"]), str(tag["Value"])) for tag in tag_set]
            )
    except Exception as exc:  # noqa: BLE001 - tags are optional on this Ceph endpoint
        warnings.append(f"source tags could not be read: {error_code(exc) or exc}")
    return request, warnings


def sampled_ranges(size: int) -> list[tuple[int, int]]:
    """Return inclusive beginning, middle, and ending sample ranges.

    Ranges are ordered by start offset and can overlap. Sizes at or below one sample
    return one range. Zero and negative sizes retain the ``(0, 0)`` sentinel."""

    if size <= SAMPLE_BYTES:
        return [(0, max(size - 1, 0))]
    starts = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
    return [(start, min(size - 1, start + SAMPLE_BYTES - 1)) for start in sorted(starts)]


def read_range(
    client: Any,
    bucket: str,
    key: str,
    start: int,
    end: int,
    version_id: str | None,
) -> bytes:
    """Read an inclusive byte range and close its response body even on failure.

    ``version_id=None`` requests the live object. Any other value selects that exact
    version. Client and body-read errors propagate after the body is closed."""

    request: dict[str, Any] = {
        "Bucket": bucket,
        "Key": key,
        "Range": f"bytes={start}-{end}",
    }
    if version_id is not None:
        request["VersionId"] = version_id
    response = client.get_object(**request)
    body = response["Body"]
    try:
        return body.read()
    finally:
        body.close()


def compare_samples(
    client: Any,
    bucket: str,
    key: str,
    source_version_id: str,
    live_version_id: str | None,
    size: int,
) -> list[str]:
    """Compare deterministic byte samples between an old version and its live copy.

    Each source read uses ``source_version_id``. Each destination read uses
    ``live_version_id``, or the live object when that value is ``None``.

    Returns:
        Ordered inclusive ranges as ``start-end`` strings.

    Raises:
        RuntimeError: If the source and destination bytes differ in any sample."""

    checked: list[str] = []
    for start, end in sampled_ranges(size):
        source = read_range(client, bucket, key, start, end, source_version_id)
        restored = read_range(client, bucket, key, start, end, live_version_id)
        if source != restored:
            raise RuntimeError(f"byte sample mismatch at {start}-{end}")
        checked.append(f"{start}-{end}")
    return checked


def copy_large_version(
    client: Any,
    bucket: str,
    key: str,
    prior: dict[str, Any],
    prior_head: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Copy an audited source version through a multipart upload.

    ``prior`` supplies the exact ``version_id`` and byte ``size``. ``prior_head`` supplies
    metadata for the destination request. Parts use consecutive inclusive byte ranges.

    Returns:
        The completion response and any source-tag warnings.

    Raises:
        RuntimeError: If a copied part has no ETag.

    Side Effects:
        Creates and completes an upload. After initiation, a copy or completion failure
        triggers an abort attempt. Abort errors do not replace the original failure."""

    create_args, warnings = multipart_create_args(
        client, bucket, key, prior["version_id"], prior_head
    )
    initiated = client.create_multipart_upload(**create_args)
    upload_id = str(initiated["UploadId"])
    parts: list[dict[str, Any]] = []
    try:
        size = int(prior["size"])
        part_number = 1
        for start in range(0, size, MULTIPART_COPY_PART_BYTES):
            end = min(size - 1, start + MULTIPART_COPY_PART_BYTES - 1)
            copied = client.upload_part_copy(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id,
                PartNumber=part_number,
                CopySource={
                    "Bucket": bucket,
                    "Key": key,
                    "VersionId": prior["version_id"],
                },
                CopySourceRange=f"bytes={start}-{end}",
            )
            copy_result = copied.get("CopyPartResult") or {}
            etag = str(copy_result.get("ETag") or "")
            if not etag:
                raise RuntimeError(f"multipart copy part {part_number} returned no ETag")
            parts.append({"ETag": etag, "PartNumber": part_number})
            part_number += 1
        completed = client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": parts},
        )
        return completed, warnings
    except Exception:
        try:
            client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        except Exception as abort_exc:  # noqa: BLE001 - preserve original failure
            warnings.append(
                f"multipart abort also failed: {error_code(abort_exc) or abort_exc}"
            )
        raise
