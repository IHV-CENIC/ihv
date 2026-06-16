"""AWS CLI and S3 input-context helpers for the sorter runtime."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ihv.subprocess_helpers import run_text_command

from .models import S3Context, SorterInputContext

IGNORED_OBJECT_NAMES = {".DS_Store", ".gitkeep"}
IGNORED_OBJECT_PREFIXES = ("._",)


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """Parse an ``s3://`` URI into bucket and prefix parts."""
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


def aws_cli_base_cmd(endpoint_url: str | None) -> list[str]:
    """Build the common AWS CLI command prefix."""
    cmd = ["aws"]
    if endpoint_url:
        cmd.extend(["--endpoint-url", endpoint_url])
    return cmd


def aws_cli_json(cmd: list[str]) -> dict[str, Any]:
    """Run an AWS CLI command and decode its JSON payload."""
    try:
        proc = run_text_command(cmd)
    except OSError as exc:
        raise RuntimeError(f"Failed to execute AWS CLI: {exc}") from exc
    if proc.returncode != 0:
        msg = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(msg)

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to decode AWS CLI JSON output: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    """List all S3 objects under a prefix, following pagination."""
    objects: list[dict[str, Any]] = []
    continuation_token: str | None = None

    while True:
        cmd = [
            *aws_cli_base_cmd(endpoint_url),
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
        ]
        if prefix:
            cmd.extend(["--prefix", prefix])
        if continuation_token:
            cmd.extend(["--continuation-token", continuation_token])

        payload = aws_cli_json(cmd)
        contents = payload.get("Contents")
        if isinstance(contents, list):
            for item in contents:
                if isinstance(item, dict) and _is_scannable_object(item):
                    objects.append(item)

        if not payload.get("IsTruncated"):
            break
        continuation_token = payload.get("NextContinuationToken")
        if not continuation_token:
            break

    return objects


def _is_scannable_object(payload: dict[str, Any]) -> bool:
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    name = Path(key).name
    return name not in IGNORED_OBJECT_NAMES and not name.startswith(IGNORED_OBJECT_PREFIXES)


def resolve_sorter_input_context(
    unsorted_root_raw: str,
    *,
    s3_endpoint_url: str | None,
) -> SorterInputContext:
    """Resolve a local or S3-backed input context for the sorter."""
    raw_value = unsorted_root_raw.strip()
    s3_mode = raw_value.lower().startswith("s3://")
    if not s3_mode:
        return SorterInputContext(
            unsorted_root=Path(raw_value).expanduser().resolve(),
            s3_mode=False,
            s3ctx=None,
            temp_dir_ctx=None,
        )

    bucket, prefix = parse_s3_uri(raw_value)
    endpoint_url = s3_endpoint_url or os.environ.get("S3_ENDPOINT_URL")
    objects = list_s3_objects(bucket, prefix, endpoint_url)
    keys = [str(obj.get("Key") or "") for obj in objects if str(obj.get("Key") or "")]
    temp_dir_ctx = tempfile.TemporaryDirectory(prefix="ihv-sort-s3-")
    virtual_root = Path("/__s3__") / bucket / (prefix or "")
    s3ctx = S3Context(
        bucket=bucket,
        prefix=prefix,
        endpoint_url=endpoint_url,
        virtual_root=virtual_root,
        temp_root=Path(temp_dir_ctx.name),
        keys=keys,
        key_set=set(keys),
        object_map={key: dict(obj) for key, obj in zip(keys, objects, strict=False)},
    )
    return SorterInputContext(
        unsorted_root=virtual_root,
        s3_mode=True,
        s3ctx=s3ctx,
        temp_dir_ctx=temp_dir_ctx,
    )
