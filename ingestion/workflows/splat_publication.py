"""Publish approved Splat exports at immutable sorted capture locations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
import re
from typing import TYPE_CHECKING
from urllib.parse import quote
from urllib.request import Request, urlopen

from botocore.exceptions import ClientError

from ingestion.storage.prefixes import sorted_set_prefix
from storage.s3.s3_client import client_error_code, is_missing_object_error

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def published_splat_key(block: str, capture_date: str, set_name: str, sha256: str) -> str:
    """Return the sorted PLY key for an explicitly approved capture, set, and digest."""
    if date.fromisoformat(capture_date).isoformat() != capture_date:
        raise ValueError("Use an ISO capture date")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*", block):
        raise ValueError("Invalid splat block")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", set_name):
        raise ValueError("Invalid splat set name")
    if not re.fullmatch(r"[a-f0-9]{64}", sha256):
        raise ValueError("Invalid splat export SHA-256")
    prefix = sorted_set_prefix(block, capture_date, "splat", set_name)
    if not prefix.startswith("IHV/SORTED/BLOCKS/"):
        raise ValueError("A published splat requires a vineyard block")
    return f"{prefix}{sha256}/splat.ply"


@dataclass(frozen=True)
class ApprovedSplat:
    """Bind a reviewed export to its capture and the verified S3 source identity."""

    block: str
    capture_date: str
    set_name: str
    splat_date: str
    sha256: str
    bytes: int
    gaussians: int
    patch_count: int
    source_key: str
    source_etag: str


def publish_approved_splat(
    client: S3Client, *, bucket: str, public_endpoint: str, approval: ApprovedSplat
) -> dict[str, str | int]:
    """Copy an approved PLY and write its public receipt after unsigned readback.

    The source export must already have SHA-256 metadata from a verified upload. An existing
    destination can be reused only when its size and digest match the approved export.
    """
    if min(approval.bytes, approval.gaussians, approval.patch_count) < 1:
        raise ValueError("An approved splat requires positive export and patch counts")
    date.fromisoformat(approval.splat_date)
    key = published_splat_key(
        approval.block, approval.capture_date, approval.set_name, approval.sha256
    )
    if key == approval.source_key:
        raise ValueError("The staging object and the published splat must use separate keys")
    try:
        destination = client.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if not is_missing_object_error(error):
            raise
        source = client.head_object(
            Bucket=bucket, Key=approval.source_key, IfMatch=approval.source_etag
        )
        if (
            source["ContentLength"] != approval.bytes
            or source.get("Metadata", {}).get("sha256") != approval.sha256
        ):
            raise ValueError("The source no longer matches the approved splat")
        try:
            client.copy_object(
                Bucket=bucket,
                Key=key,
                CopySource={"Bucket": bucket, "Key": approval.source_key},
                CopySourceIfMatch=source["ETag"],
                IfNoneMatch="*",
            )
        except ClientError as copy_error:
            if client_error_code(copy_error) not in {"412", "PreconditionFailed"}:
                raise
        destination = client.head_object(Bucket=bucket, Key=key)
    if (
        destination["ContentLength"] != approval.bytes
        or destination.get("Metadata", {}).get("sha256") != approval.sha256
    ):
        raise ValueError("The sorted publication does not match the approved splat")

    public_root = f"{public_endpoint.rstrip('/')}/{quote(bucket, safe='')}"
    request = Request(f"{public_root}/{quote(key)}", headers={"Range": "bytes=0-3"})
    with urlopen(request, timeout=30) as response:
        if (
            response.status != 206
            or response.read(5) != b"ply\n"
            or response.headers.get("Content-Range") != f"bytes 0-3/{approval.bytes}"
        ):
            raise ValueError("The unsigned range read does not match the approved PLY")

    receipt: dict[str, str | int] = {
        "schema_version": 1,
        "publication": "published",
        "block": approval.block,
        "capture_date": approval.capture_date,
        "set_name": approval.set_name,
        "splat_date": approval.splat_date,
        "gaussians": approval.gaussians,
        "patch_count": approval.patch_count,
        "object_key": key,
        "sha256": approval.sha256,
        "bytes": approval.bytes,
    }
    receipt_key = key.rsplit("/", 1)[0] + "/publication.json"
    try:
        client.put_object(
            Bucket=bucket,
            Key=receipt_key,
            Body=(json.dumps(receipt, indent=2) + "\n").encode(),
            ContentType="application/json",
            IfNoneMatch="*",
        )
    except ClientError as error:
        if client_error_code(error) not in {"412", "PreconditionFailed"}:
            raise
    with urlopen(f"{public_root}/{quote(receipt_key)}", timeout=30) as response:
        if json.load(response) != receipt:
            raise ValueError("The public receipt differs from the approved splat")
    return receipt
