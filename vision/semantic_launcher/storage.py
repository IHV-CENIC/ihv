"""Read and publish S3 records and media for semantic launcher stages."""

from __future__ import annotations

import json
import os
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from common.io.file_hashes import sha256_file
from common.s3.client import is_missing_object_error

BUCKET = "ihv-cenic"


def client():
    """Create an S3 client for the endpoint selected by the worker environment.

    Returns:
        Boto3 S3 client using ``S3_ENDPOINT_URL`` and standard AWS credentials.

    Raises:
        KeyError: If ``S3_ENDPOINT_URL`` is absent.
    """
    return boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def read_json(s3, key: str) -> dict:
    """Read and decode one JSON object from the launcher bucket.

    Args:
        s3: S3 client used for the object read.
        key: Object key within ``BUCKET``.

    Returns:
        Decoded JSON value without schema validation.

    Raises:
        json.JSONDecodeError: If the object body is invalid JSON.
    """
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def write_json(s3, key: str, value: dict) -> None:
    """Publish a sorted, indented JSON record with one trailing newline.

    Args:
        s3: S3 client used to replace the object.
        key: Destination key within ``BUCKET``.
        value: JSON-serializable record to publish as ``application/json``.

    Raises:
        TypeError: If the record contains values that JSON cannot serialize.
    """
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=(json.dumps(value, indent=2, sort_keys=True) + "\n").encode(),
        ContentType="application/json",
    )


def read_optional_json(s3, key: str) -> dict | None:
    """Read one JSON record, or ``None`` when the object does not exist.

    Args:
        s3: S3 client used for the object read.
        key: Object key within ``BUCKET``.

    Returns:
        Decoded JSON value, or ``None`` for a missing object.

    Raises:
        botocore.exceptions.ClientError: For any S3 error other than a missing object.
        json.JSONDecodeError: If the object body is invalid JSON.
    """
    try:
        return read_json(s3, key)
    except ClientError as exc:
        if is_missing_object_error(exc):
            return None
        raise


def upload_checked(s3, path: Path, key: str, *, content_type: str | None = None) -> dict:
    """Hash and upload one local file, then check the stored object length.

    Args:
        s3: S3 client for the upload and the length check.
        path: Local file to publish.
        key: Destination key within ``BUCKET``.
        content_type: Optional media type for the stored object.

    Returns:
        Record with the key, the local byte length, and the local SHA-256 digest.

    Raises:
        ValueError: If the stored byte length differs from the local file.
        OSError: If the local file cannot be hashed or inspected.

    This checks the remote length. A full check later reads the stored bytes.
    """
    digest = sha256_file(path)
    size = path.stat().st_size
    extra = {"ExtraArgs": {"ContentType": content_type}} if content_type else {}
    s3.upload_file(str(path), BUCKET, key, **extra)
    if s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"] != size:
        raise ValueError(f"published object has a different byte count: {key}")
    return {"key": key, "bytes": size, "sha256": digest}
