"""Shared S3 and checksum contract for launcher stages."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import boto3

BUCKET = "ihv-cenic"


def client():
    return boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def read_json(s3, key: str) -> dict:
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def write_json(s3, key: str, value: dict) -> None:
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=(json.dumps(value, indent=2, sort_keys=True) + "\n").encode(),
        ContentType="application/json",
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(4 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()
