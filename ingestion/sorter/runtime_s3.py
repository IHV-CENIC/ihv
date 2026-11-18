"""AWS CLI and S3 input-context helpers for the sorter runtime."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import storage.s3.s3_cli as _s3_cli
from ingestion.sorter.models import S3Context, SorterInputContext
from storage.s3.s3_object_metadata import is_scannable_s3_object_key
from storage.s3.s3_uri import parse_s3_uri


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
    objects = [
        item
        for item in _s3_cli.list_s3_objects(bucket, prefix, endpoint_url)
        if is_scannable_s3_object_key(item.get("Key"))
    ]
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
