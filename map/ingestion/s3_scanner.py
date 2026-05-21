"""S3 scanner for sorted map media assets."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

DEFAULT_SORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/"
DEFAULT_SAMPLE_LIMIT = 5
IGNORED_OBJECT_NAMES = {".DS_Store", ".gitkeep"}

ObjectLister = Callable[[str, str, str | None], list[dict[str, Any]]]


@dataclass(frozen=True)
class SortedMediaObject:
    """One S3 object discovered under the sorted-media prefix."""

    bucket: str
    key: str
    relative_path: str
    size: int
    last_modified: str | None
    etag: str | None

    @classmethod
    def from_s3_object(
        cls,
        *,
        bucket: str,
        sorted_prefix: str,
        payload: Mapping[str, Any],
    ) -> "SortedMediaObject":
        """Build a normalized object record from AWS CLI object metadata."""

        key = str(payload["Key"]).strip("/")
        return cls(
            bucket=bucket,
            key=key,
            relative_path=_relative_key(key, sorted_prefix),
            size=int(payload.get("Size") or 0),
            last_modified=_optional_str(payload.get("LastModified")),
            etag=_clean_etag(payload.get("ETag")),
        )


@dataclass(frozen=True)
class SortedMediaSet:
    """A parent-prefix group of sorted media objects."""

    bucket: str
    set_prefix: str
    relative_set_path: str
    object_count: int
    total_size: int
    latest_modified: str | None
    sample_keys: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable set summary."""

        return {
            "bucket": self.bucket,
            "set_prefix": self.set_prefix,
            "relative_set_path": self.relative_set_path,
            "object_count": self.object_count,
            "total_size": self.total_size,
            "latest_modified": self.latest_modified,
            "sample_keys": list(self.sample_keys),
        }


@dataclass(frozen=True)
class SortedMediaScan:
    """Summary of objects and parent-prefix groups under a sorted-media S3 prefix."""

    bucket: str
    prefix: str
    object_count: int
    total_size: int
    set_count: int
    sets: tuple[SortedMediaSet, ...]

    def to_dict(self, *, set_limit: int | None = None) -> dict[str, Any]:
        """Return a JSON-serializable scan summary."""

        sets = self.sets[:set_limit] if set_limit is not None else self.sets
        return {
            "bucket": self.bucket,
            "prefix": self.prefix,
            "object_count": self.object_count,
            "total_size": self.total_size,
            "set_count": self.set_count,
            "returned_set_count": len(sets),
            "sets": [item.to_dict() for item in sets],
        }


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """Parse an `s3://` URI into bucket and prefix parts."""

    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    body = value[5:]
    bucket, _, prefix = body.partition("/")
    bucket = bucket.strip()
    prefix = prefix.strip("/")
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    return bucket, prefix


def scan_sorted_media(
    uri: str = DEFAULT_SORTED_MEDIA_URI,
    *,
    endpoint_url: str | None = None,
    object_lister: ObjectLister | None = None,
    sample_limit: int = DEFAULT_SAMPLE_LIMIT,
) -> SortedMediaScan:
    """Scan sorted media objects and group them by parent S3 prefix.

    The first scanner pass deliberately stops at object inventory and parent-prefix grouping.
    The next ingestion step will parse those groups into map dataset records.
    """

    bucket, prefix = parse_s3_uri(uri)
    sorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, sorted_prefix, endpoint_url)
        if _is_scannable_object(payload)
    ]
    sets = _group_objects(bucket, sorted_prefix, objects, sample_limit=sample_limit)
    return SortedMediaScan(
        bucket=bucket,
        prefix=sorted_prefix,
        object_count=len(objects),
        total_size=sum(item.size for item in objects),
        set_count=len(sets),
        sets=tuple(sets),
    )


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None = None,
) -> list[dict[str, Any]]:
    """List all S3 objects under a prefix using the AWS CLI."""

    objects: list[dict[str, Any]] = []
    continuation_token: str | None = None
    while True:
        command = _aws_cli_base(endpoint_url)
        command.extend(["s3api", "list-objects-v2", "--bucket", bucket])
        if prefix:
            command.extend(["--prefix", prefix])
        if continuation_token:
            command.extend(["--continuation-token", continuation_token])

        payload = _aws_cli_json(command)
        contents = payload.get("Contents")
        if isinstance(contents, list):
            objects.extend(item for item in contents if isinstance(item, dict))
        if not payload.get("IsTruncated"):
            return objects
        continuation_token = _optional_str(payload.get("NextContinuationToken"))
        if not continuation_token:
            return objects


def _group_objects(
    bucket: str,
    sorted_prefix: str,
    objects: Iterable[SortedMediaObject],
    *,
    sample_limit: int,
) -> list[SortedMediaSet]:
    groups: dict[str, list[SortedMediaObject]] = {}
    for item in objects:
        relative_parent = str(Path(item.relative_path).parent)
        if relative_parent == ".":
            relative_parent = ""
        groups.setdefault(relative_parent, []).append(item)

    sets = []
    for relative_parent, members in sorted(groups.items()):
        members.sort(key=lambda item: item.key)
        latest_modified = max(
            (item.last_modified for item in members if item.last_modified),
            default=None,
        )
        set_prefix = "/".join(
            part for part in (sorted_prefix, relative_parent.strip("/")) if part
        )
        sets.append(
            SortedMediaSet(
                bucket=bucket,
                set_prefix=set_prefix,
                relative_set_path=relative_parent,
                object_count=len(members),
                total_size=sum(item.size for item in members),
                latest_modified=latest_modified,
                sample_keys=tuple(item.key for item in members[:sample_limit]),
            )
        )
    return sets


def _relative_key(key: str, prefix: str) -> str:
    prefix = prefix.strip("/")
    if prefix and key.startswith(f"{prefix}/"):
        return key[len(prefix) + 1 :]
    return key


def _is_scannable_object(payload: Mapping[str, Any]) -> bool:
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    return Path(key).name not in IGNORED_OBJECT_NAMES


def _aws_cli_base(endpoint_url: str | None) -> list[str]:
    command = ["aws"]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    return command


def _aws_cli_json(command: list[str]) -> dict[str, Any]:
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(message)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def _clean_etag(value: Any) -> str | None:
    text = _optional_str(value)
    return text.strip('"') if text else None


def _optional_str(value: Any) -> str | None:
    return str(value) if value is not None else None
