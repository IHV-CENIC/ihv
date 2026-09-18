"""Bind a verified sorting copy to fresh S3 LIST identities for legacy baseline carry."""

from __future__ import annotations

from typing import Any


def listed_identity(client: Any, bucket: str, key: str) -> list[Any]:
    """Read an exact object's full-precision identity and guard it with conditional HEAD.

    LIST retains Ceph's fractional server timestamp, unlike HTTP-date HEAD responses.
    The caller holds the shared media-operation lease throughout the copy or reconciliation.
    """
    rows = client.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1).get("Contents", [])
    if not rows or rows[0]["Key"] != key:
        raise RuntimeError(f"Object missing during copy identity check: {key}")
    row = rows[0]
    head = client.head_object(Bucket=bucket, Key=key, IfMatch=row["ETag"])
    if (
        head["ETag"] != row["ETag"]
        or head["ContentLength"] != row["Size"]
        or int(head["LastModified"].timestamp()) != int(row["LastModified"].timestamp())
    ):
        raise RuntimeError(f"Object changed during copy identity check: {key}")
    return [row["Size"], row["ETag"], row["LastModified"].isoformat()]
