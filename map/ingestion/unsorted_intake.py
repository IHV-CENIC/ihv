"""Unsorted S3 intake scanning and sorting-candidate planning."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.metadata_report import (
    SidecarLoader,
    load_s3_text_object,
)
from map.ingestion.s3_scanner import (
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import list_s3_objects
from map.ingestion.unsorted_intake_metadata import (
    parse_sidecar_gps_points_text as _parse_sidecar_gps_points_text,
)
from map.ingestion import unsorted_intake_sets as _set_helpers

DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV_UPLOAD/_sorted_data/BLOCKS"

_group_path = _set_helpers._group_path
_is_intake_object = _set_helpers._is_intake_object
_set_records = _set_helpers._set_records
_sorting_candidate = _set_helpers._sorting_candidate
_summary = _set_helpers._summary

parse_sidecar_gps_points_text = _parse_sidecar_gps_points_text


@dataclass(frozen=True)
class UnsortedIntakeOptions:
    """Options for unsorted upload intake scanning."""

    uri: str = DEFAULT_UNSORTED_MEDIA_URI
    endpoint_url: str | None = None
    sorted_prefix: str = DEFAULT_SORTED_PREFIX
    sample_limit: int = 25
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = False


def build_unsorted_media_intake_report(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
) -> dict[str, Any]:
    """Build an unsorted-media intake manifest from S3 object inventory."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=unsorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, unsorted_prefix, config.endpoint_url)
        if _is_intake_object(payload)
    ]
    sets = _set_records(
        bucket,
        unsorted_prefix,
        objects,
        sorted_prefix=config.sorted_prefix,
        sample_limit=config.sample_limit,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=sidecar_loader or load_s3_text_object,
    )
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": config.uri,
        },
        "summary": _summary(objects, sets),
        "sets": sets,
    }


def write_unsorted_media_intake_report(
    output_path: str | Path,
    options: UnsortedIntakeOptions | None = None,
) -> Path:
    """Generate and write an unsorted-media intake report."""

    path = Path(output_path)
    report = build_unsorted_media_intake_report(options)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
