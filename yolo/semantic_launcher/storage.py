"""Read and publish JSON records for semantic launcher stages."""

from __future__ import annotations

import json
import os

import boto3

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
