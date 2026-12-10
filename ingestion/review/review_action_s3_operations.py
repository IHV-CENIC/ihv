"""Execute guarded review-action S3 mutations through boto3.

Callers decide which objects are safe to change. This module owns verified copy, source-delete,
lineage-marker, and rollback side effects. ``ingestion.storage.s3_clients`` builds the client,
and ``review_action_s3_transport`` inspects sources.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping
from urllib.parse import urlencode

from ingestion.review import review_action_s3_transport as s3_transport
from ingestion.review.review_action_s3_destinations import (
    destination_matches_source,
    existing_destination_copy_state,
)
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client
from storage.s3.s3_client import is_missing_object_error
from storage.s3.s3_copy_receipt import listed_identity
from storage.s3.s3_object_metadata import normalize_s3_etag
from storage.s3.s3_uri import parse_s3_uri


def execute_copy_operation(
    bucket: str,
    source_key: str,
    destination_key: str,
    expected_etag: str,
    expected_size: int | None,
    copy_tags: Mapping[str, object],
    endpoint_url: str | None,
    *,
    allow_size_only_destination: bool = False,
) -> dict[str, object]:
    """Execute one guarded copy/tagging operation through a boto3 S3 client.

    Args:
        bucket: S3 bucket containing both source and destination keys.
        source_key: Existing unsorted source object key.
        destination_key: Sorted destination object key.
        expected_etag: ETag recorded in the approved operation.
        expected_size: Size recorded in the approved operation, when present.
        copy_tags: Tags to replace on the copied destination object.
        endpoint_url: Optional S3-compatible endpoint URL.
        allow_size_only_destination: Whether duplicate-source moves can reuse an existing
            same-size destination when ETags differ.

    Returns:
        Copy execution state used by the review-action report builder.

    Raises:
        FileExistsError: If an existing destination does not match the approved source.
        FileNotFoundError: If the source is absent and the destination is not verified.
        RuntimeError: If S3 checks or copy verification fail.
        ValueError: If the source ETag has drifted from the approval payload.
    """

    from botocore.exceptions import ClientError

    client = s3_client(DEFAULT_PROFILE, endpoint_url)
    source_payload = s3_transport.head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    source_identity = None
    if source_payload is not None:
        source_identity = listed_identity(client, bucket, source_key)
        if source_identity[:2] != [source_payload["ContentLength"], source_payload["ETag"]]:
            raise RuntimeError(f"source changed before copy: {source_key}")
    try:
        destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    except ClientError as exc:
        if not is_missing_object_error(exc):
            raise RuntimeError(
                f"destination object check failed for {destination_key}: {exc}"
            ) from exc
    else:
        destination_state = existing_destination_copy_state(
            source_payload,
            destination_payload,
            expected_etag=expected_etag,
            expected_size=expected_size,
            allow_size_only_destination=allow_size_only_destination,
        )
        if destination_state is not None:
            _write_verified_copy_tags(client, bucket, destination_key, copy_tags)
            # Existing multipart size-only matches do not prove a baseline can move.
            if (
                source_identity
                and source_payload is not None
                and source_payload["ETag"] == destination_payload["ETag"]
            ):
                destination_state["verified_copy"] = _copy_receipt(
                    client,
                    bucket,
                    source_key,
                    destination_key,
                    source_identity,
                    destination_payload,
                )
            return destination_state
        raise FileExistsError(destination_key)
    if source_payload is None:
        raise FileNotFoundError(
            f"source object is missing and destination is not verified: {source_key}"
        )
    client.copy(
        CopySource={"Bucket": bucket, "Key": source_key},
        Bucket=bucket,
        Key=destination_key,
        ExtraArgs={
            "CopySourceIfMatch": source_payload["ETag"],
            "TaggingDirective": "REPLACE",
            "Tagging": urlencode({str(key): str(value) for key, value in copy_tags.items()}),
        },
    )
    destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    if not destination_matches_source(
        source_payload,
        destination_payload,
        expected_etag=expected_etag,
        allow_destination_multipart_etag=True,
    ):
        raise RuntimeError(f"destination copy mismatch for {destination_key}")
    _write_verified_copy_tags(client, bucket, destination_key, copy_tags)
    if listed_identity(client, bucket, source_key) != source_identity:
        raise RuntimeError(f"source changed during copy: {source_key}")
    return {
        "destination_state": "copied",
        "source_present": True,
        "verified_copy": _copy_receipt(
            client, bucket, source_key, destination_key, source_identity, destination_payload
        ),
    }


def _copy_receipt(
    client, bucket, source_key, destination_key, source_identity, destination_payload
):
    """Retain exact identities after a guarded copy; this is not a content checksum."""
    destination_identity = listed_identity(client, bucket, destination_key)
    if destination_identity[:2] != [
        destination_payload["ContentLength"],
        destination_payload["ETag"],
    ] or int(datetime.fromisoformat(destination_identity[2]).timestamp()) != int(
        destination_payload["LastModified"].timestamp()
    ):
        raise RuntimeError(f"destination changed before copy receipt: {destination_key}")
    return {
        "version": 1,
        "bucket": bucket,
        "source_key": source_key,
        "destination_key": destination_key,
        "source_identity": source_identity,
        "destination_identity": destination_identity,
    }


def _write_verified_copy_tags(
    client: Any, bucket: str, key: str, copy_tags: Mapping[str, object]
) -> None:
    """Write and verify tags even when the storage backend drops copy-request tags."""

    expected = {str(name): str(value) for name, value in copy_tags.items()}
    client.put_object_tagging(
        Bucket=bucket,
        Key=key,
        Tagging={
            "TagSet": [{"Key": name, "Value": value} for name, value in expected.items()]
        },
    )
    actual = {
        item["Key"]: item["Value"]
        for item in client.get_object_tagging(Bucket=bucket, Key=key)["TagSet"]
    }
    if actual != expected:
        raise RuntimeError(f"destination tag mismatch for {key}")


def execute_source_delete(
    bucket: str,
    source_key: str,
    expected_etag: str,
    endpoint_url: str | None,
) -> str:
    """Delete one source key after verifying its ETag.

    Returns:
        ``deleted`` when the source was removed, or ``already_absent`` for idempotent reruns.
    """

    client = s3_client(DEFAULT_PROFILE, endpoint_url)
    source_payload = s3_transport.head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    if source_payload is None:
        return "already_absent"
    client.delete_object(Bucket=bucket, Key=source_key)
    if s3_transport.head_source_or_none(client, bucket, source_key, "") is not None:
        raise RuntimeError(f"source delete verification failed for {source_key}")
    return "deleted"


def execute_generated_text_object(
    bucket: str,
    destination_key: str,
    content: str,
    content_type: str,
    endpoint_url: str | None,
) -> str:
    """Create or verify one reserved plaintext lineage marker.

    Existing byte-identical markers are accepted for idempotent retries. Any different object
    at the reserved destination blocks media movement.
    """

    from botocore.exceptions import ClientError

    client = s3_client(DEFAULT_PROFILE, endpoint_url)
    expected = content.encode("utf-8")
    try:
        client.head_object(Bucket=bucket, Key=destination_key)
    except ClientError as exc:
        if not is_missing_object_error(exc):
            raise RuntimeError(
                f"lineage marker check failed for {destination_key}: {exc}"
            ) from exc
    else:
        existing = client.get_object(Bucket=bucket, Key=destination_key)
        body = existing.get("Body")
        actual = body.read() if body is not None else b""
        if actual == expected:
            return "already_present"
        raise FileExistsError(destination_key)
    client.put_object(
        Bucket=bucket,
        Key=destination_key,
        Body=expected,
        ContentType=content_type,
    )
    written = client.get_object(Bucket=bucket, Key=destination_key)
    body = written.get("Body")
    actual = body.read() if body is not None else b""
    if actual != expected:
        raise RuntimeError(f"lineage marker verification failed for {destination_key}")
    return "written"


def execute_rollback_operation(
    operation: Mapping[str, object],
    endpoint_url: str | None,
) -> None:
    """Delete one approved destination after verifying its source object.

    Args:
        operation: Rollback operation with source ETag and destination URI fields.
        endpoint_url: Optional S3-compatible endpoint URL.

    Raises:
        FileNotFoundError: If the approved destination no longer exists.
        RuntimeError: If source verification or destination inspection fails.
        ValueError: If the rollback operation has no destination or the source ETag changed.
    """

    from botocore.exceptions import ClientError

    try:
        bucket, _destination_prefix = parse_s3_uri(str(operation.get("destination_uri") or ""))
    except ValueError:
        bucket = ""
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = normalize_s3_etag(operation.get("source_etag"))
    if not bucket or not destination_key:
        raise ValueError("rollback operation is missing destination bucket or key")
    client = s3_client(DEFAULT_PROFILE, endpoint_url)
    source_payload = s3_transport.head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    if source_payload is None:
        raise RuntimeError(f"source object check failed for {source_key}: source is missing")
    try:
        client.head_object(Bucket=bucket, Key=destination_key)
    except ClientError as exc:
        if is_missing_object_error(exc):
            raise FileNotFoundError(destination_key) from exc
        raise RuntimeError(
            f"destination object check failed for {destination_key}: {exc}"
        ) from exc
    client.delete_object(Bucket=bucket, Key=destination_key)


__all__ = [
    "execute_copy_operation",
    "execute_generated_text_object",
    "execute_rollback_operation",
    "execute_source_delete",
]
