"""Publish approved Splat exports at immutable sorted capture locations."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import date
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import quote
from urllib.request import Request, urlopen

from botocore.exceptions import ClientError

from ingestion.storage.prefixes import sorted_set_prefix
from common.s3.client import client_error_code, is_missing_object_error

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

APPROVED_SPLATS_REGISTRY = Path(__file__).resolve().parents[1] / "config/approved_splats.json"
PUBLIC_S3_ENDPOINT = "https://s3-west.nrp-nautilus.io"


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


def read_approved_splats(registry: Mapping[str, Any]) -> list[ApprovedSplat]:
    """Return the approvals of one reviewed registry document.

    Each record holds the :class:`ApprovedSplat` fields and the ``reason`` for our approval.

    Raises:
        ValueError: The schema is unknown, a record has missing, extra, or untyped fields or
            no reason, or two records name the same published key.
    """
    if registry.get("schema_version") != 1 or not isinstance(registry.get("approvals"), list):
        raise ValueError("The approved splat registry needs schema 1 and an approvals list")
    types = {
        item.name: int if item.type in {"int", int} else str for item in fields(ApprovedSplat)
    }
    approvals: list[ApprovedSplat] = []
    keys: set[str] = set()
    for record in registry["approvals"]:
        if not isinstance(record, dict) or set(record) != {*types, "reason"}:
            raise ValueError(f"An approval needs exactly {sorted(types)} and a reason")
        if not isinstance(record["reason"], str) or not record["reason"].strip():
            raise ValueError("An approval needs the reason for our approval")
        values = {name: record[name] for name in types}
        for name, kind in types.items():
            if type(values[name]) is not kind:
                raise ValueError(f"The approval field {name} must be {kind.__name__}")
        approval = ApprovedSplat(**values)
        key = published_splat_key(
            approval.block, approval.capture_date, approval.set_name, approval.sha256
        )
        if key in keys:
            raise ValueError(f"Two approvals name the published splat {key}")
        keys.add(key)
        approvals.append(approval)
    return approvals


def publish_approved_splats(
    client_factory: Callable[[], S3Client],
    *,
    bucket: str,
    public_endpoint: str,
    approvals: Sequence[ApprovedSplat],
    publish: Callable[..., dict[str, str | int]] = publish_approved_splat,
) -> dict[str, Any]:
    """Publish each approval and list it only after its public receipt verifies.

    A storage, network, or verification error of one approval goes into ``failed`` and the
    other approvals continue. Other errors stop the batch. No approval builds no client.
    """
    published: list[dict[str, str | int]] = []
    failed: list[dict[str, str]] = []
    client = client_factory() if approvals else None
    for approval in approvals:
        try:
            published.append(
                publish(
                    client, bucket=bucket, public_endpoint=public_endpoint, approval=approval
                )
            )
        except (ClientError, OSError, ValueError) as error:
            failed.append(
                {
                    "block": approval.block,
                    "capture_date": approval.capture_date,
                    "set_name": approval.set_name,
                    "sha256": approval.sha256,
                    "error": f"{type(error).__name__}: {error}",
                }
            )
    status = "publication_failed" if failed else "published" if published else "no_approvals"
    return {
        "schema_version": 1,
        "bucket": bucket,
        "execution_status": status,
        "published": published,
        "failed": failed,
        "summary": {
            "approval_count": len(approvals),
            "published_count": len(published),
            "failed_count": len(failed),
        },
    }
