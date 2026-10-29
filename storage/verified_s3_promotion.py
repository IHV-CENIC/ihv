"""Promote a pinned object without overwriting a publication or losing copied parts."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
import time
from uuid import uuid4

from storage.scripts.s3_operation_lock import (
    enqueue_operation_lock,
    operation_lock_is_ready,
    release_operation_lock,
)
from storage.scripts.s3_operation_lock_stores import Boto3OperationLockStore
from hashlib import sha256
import json
from typing import Any

from botocore.exceptions import ClientError

from storage.s3_object_metadata import normalize_s3_etag
from storage.s3_uri import parse_s3_uri

_PART_SIZE = 64 * 1024 * 1024
_SAMPLE_SIZE = 64 * 1024
_COPY_BUDGET_SECONDS = 120


class PromotionPending(TimeoutError):
    """Publication yielded normally and can resume without spending a failure retry."""


def _promote_locked(
    client: Any,
    source: Mapping[str, Any],
    destination_uri: str,
    progress: dict[str, Any],
    save: Callable[[], None],
) -> dict[str, Any]:
    """Copy an approved source while the caller holds its publication lease.

    Args:
        client: Existing bounded S3 client.
        source: Exact URI, ETag, byte count and previously verified file SHA-256.
        destination_uri: New canonical object beneath ``IHV/PUBLISHED/``.
        progress: Durable binding, upload ID and completed part receipts.
        save: Persist progress before upload and after each copied part.

    Returns:
        Destination identity and deterministic byte-sample verification.

    Raises:
        ValueError: Source identity, checkpoint or copied bytes do not match.
        FileExistsError: An unrelated destination already occupies the key.
        Exception: Transport failures retain the checkpoint for a later tick.
    """
    bucket, key = parse_s3_uri(destination_uri)
    source_bucket, source_key = parse_s3_uri(str(source["uri"]))
    if not key.startswith("IHV/PUBLISHED/") or (bucket, key) == (source_bucket, source_key):
        raise ValueError("Promotion requires a separate canonical publication key")
    size = source["bytes"]
    digest = str(source["sha256"])
    if type(size) is not int or size <= 0 or len(digest) != 64:
        raise ValueError("Promotion requires a verified source size and SHA-256")
    int(digest, 16)
    binding = sha256(
        json.dumps([dict(source), destination_uri], sort_keys=True).encode()
    ).hexdigest()
    if progress.get("binding", binding) != binding:
        raise ValueError("Promotion input differs from the durable checkpoint")
    source_args = {"Bucket": source_bucket, "Key": source_key, "IfMatch": source["etag"]}
    if source.get("version_id"):
        source_args["VersionId"] = source["version_id"]
    head = client.head_object(**source_args)
    if head["ContentLength"] != size or normalize_s3_etag(head["ETag"]) != normalize_s3_etag(
        source["etag"]
    ):
        raise ValueError("Source identity differs from the approved object")
    if (
        size <= 1024 * 1024
        and sha256(_read(client, {**source_args, "Range": f"bytes=0-{size - 1}"})).hexdigest()
        != digest
    ):
        raise ValueError("Small source object SHA-256 differs from qualification")
    metadata = {"ihv-source-sha256": digest, "ihv-promotion-binding": binding}
    destination = _head(client, bucket, key)
    if destination is None:
        if not progress.get("upload_id"):
            upload = client.create_multipart_upload(
                Bucket=bucket,
                Key=key,
                Metadata=metadata,
                ContentType=(
                    "image/tiff; application=geotiff; profile=cloud-optimized"
                    if key.endswith(".tif")
                    else "application/json"
                ),
                CacheControl="public,max-age=86400",
            )
            progress.update(binding=binding, upload_id=upload["UploadId"], parts=[])
            save()
        copy_source = {"Bucket": source_bucket, "Key": source_key}
        if source.get("version_id"):
            copy_source["VersionId"] = source["version_id"]
        completed = {part["PartNumber"] for part in progress["parts"]}
        deadline = time.monotonic() + _COPY_BUDGET_SECONDS
        for number, start in enumerate(range(0, size, _PART_SIZE), start=1):
            if number in completed:
                continue
            if time.monotonic() >= deadline:
                raise PromotionPending("Copy budget reached; remaining parts resume next tick")
            copied = client.upload_part_copy(
                Bucket=bucket,
                Key=key,
                UploadId=progress["upload_id"],
                PartNumber=number,
                CopySource=copy_source,
                CopySourceIfMatch=source["etag"],
                CopySourceRange=f"bytes={start}-{min(start + _PART_SIZE, size) - 1}",
            )
            progress["parts"].append(
                {"PartNumber": number, "ETag": copied["CopyPartResult"]["ETag"]}
            )
            save()
        client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=progress["upload_id"],
            MultipartUpload={
                "Parts": sorted(progress["parts"], key=lambda part: part["PartNumber"])
            },
            IfNoneMatch="*",
        )
        destination = _head(client, bucket, key)
    if destination is None:
        raise RuntimeError("Completed promotion is not yet visible")
    if destination["ContentLength"] != size or any(
        destination.get("Metadata", {}).get(k) != v for k, v in metadata.items()
    ):
        raise FileExistsError(destination_uri)
    width = min(size, _SAMPLE_SIZE)
    for start in sorted({0, max(0, (size - width) // 2), size - width}):
        source_bytes = _read(
            client, {**source_args, "Range": f"bytes={start}-{start + width - 1}"}
        )
        destination_bytes = _read(
            client,
            {
                "Bucket": bucket,
                "Key": key,
                "IfMatch": destination["ETag"],
                "Range": f"bytes={start}-{start + width - 1}",
            },
        )
        if len(source_bytes) != width or destination_bytes != source_bytes:
            raise ValueError("Promoted object bytes differ from the pinned source")
    result = {
        "uri": destination_uri,
        "etag": destination["ETag"],
        "bytes": size,
        "version_id": destination.get("VersionId"),
        "sample_verified": True,
        "binding": binding,
    }
    progress["result"] = result
    save()
    return result


def _head(client: Any, bucket: str, key: str) -> dict[str, Any] | None:
    """Return an object head, treating only explicit missing-object codes as absent."""
    try:
        return client.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if str(error.response.get("Error", {}).get("Code")) in {
            "404",
            "NoSuchKey",
            "NotFound",
        }:
            return None
        raise


def _read(client: Any, request: dict[str, Any]) -> bytes:
    """Read and close one bounded conditional range."""
    response = client.get_object(**request)
    body = response["Body"]
    start, end = map(int, request["Range"].removeprefix("bytes=").split("-"))
    try:
        return body.read(end - start + 2)
    finally:
        body.close()


@contextmanager
def _promotion_lease(client, destination_uri, progress, save):
    """Serialize publication writers with the existing server-ordered lease queue.

    The direct-ODM scheduler serializes journal consumers. A stable ticket lets that
    consumer resume after a crash, without expiring a possibly active copy.
    """
    token = progress.setdefault("lease_token", uuid4().hex)
    save()
    bucket, _ = parse_s3_uri(destination_uri)
    key = (
        "IHV_UPLOAD/_coordination/recovery-publication/"
        + sha256(destination_uri.encode()).hexdigest()
    )
    store = Boto3OperationLockStore(client, bucket=bucket, key=key)
    enqueue_operation_lock(
        store,
        token=token,
        operation="recovery-publication",
        owner=destination_uri,
        expires_at=datetime.max.replace(tzinfo=timezone.utc),
    )
    time.sleep(2)
    if not operation_lock_is_ready(store, token, datetime.now(timezone.utc)):
        raise PromotionPending("Publication is waiting for its existing lease")
    try:
        yield
    finally:
        release_operation_lock(store, token)


def promote_verified_object(
    client: Any,
    source: Mapping[str, Any],
    destination_uri: str,
    progress: dict[str, Any],
    save: Callable[[], None],
) -> dict[str, Any]:
    """Promote a verified object under a durable publication lease.

    Args:
        client: Existing bounded S3 transport.
        source: Approved URI, ETag, byte count and file SHA-256.
        destination_uri: Canonical publication object.
        progress: Durable lease and copied-part checkpoint.
        save: Persist the checkpoint before each side effect.

    Returns:
        Pinned destination identity and sample verification.

    Raises:
        ValueError: Source or checkpoint identity differs.
        FileExistsError: Destination belongs to a different publication.
        TimeoutError: Another publication owns the destination lease.
    """
    _, key = parse_s3_uri(destination_uri)
    if not key.startswith("IHV/PUBLISHED/"):
        raise ValueError("Promotion requires a canonical publication key")
    with _promotion_lease(client, destination_uri, progress, save):
        try:
            return _promote_locked(client, source, destination_uri, progress, save)
        except ClientError as error:
            if str(error.response.get("Error", {}).get("Code")) == "NoSuchUpload":
                progress.pop("upload_id", None)
                progress.pop("parts", None)
                save()
                raise TimeoutError(
                    "Expired multipart upload will restart on the next tick"
                ) from error
            raise
