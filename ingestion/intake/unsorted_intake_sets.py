"""Own grouped batch assembly for unsorted intake set planning.

``build_set_records`` and ``is_intake_object`` are the public batching
operations. They take :class:`ingestion.media.media_set_record_options.SetRecordOptions`.
Per-set metadata, GPS, spatial, and sorting work lives in
:mod:`ingestion.intake.unsorted_intake_set_records`.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.storage.object_grouping import (
    group_items_by_key as _group_items_by_key,
)
from ingestion.media.media_set_record_options import SetRecordOptions
from ingestion.storage.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.intake.unsorted_intake_grouping import (
    group_path as _group_path,
)
from ingestion.intake.unsorted_intake_set_records import build_set_record as _build_set_record
from storage.s3.s3_object_metadata import (
    is_scannable_s3_object_key as _is_scannable_s3_object_key,
)
from storage.scripts.nextcloud_temp_files import (
    is_nextcloud_temporary_file as _is_nextcloud_temporary_file,
)

__all__ = [
    "build_set_records",
    "is_intake_object",
]


def build_set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[_S3MediaObject],
    *,
    options: SetRecordOptions,
) -> list[dict[str, Any]]:
    """Build serialized records for each grouped unsorted media set.

    Args:
        bucket: S3 bucket containing the unsorted source objects.
        unsorted_prefix: Source prefix used to retain original set locations.
        objects: Listed objects to group into capture sets.
        options: Shared construction settings and bounded processing limits.

    Returns:
        Complete independently analyzed set records in lexical capture-path order.
        Report-level grouping later
        combines loose single-block source media across partial reports.
    """
    groups = _group_items_by_key(objects, lambda item: _group_path(item.relative_path))
    if options.max_sets is not None:
        groups = groups[: options.max_sets]
    records: list[dict[str, Any]] = []
    embedded_sets_used = 0
    for relative_set_path, members in groups:
        embedded_allowed = options.parse_embedded_gps_content and (
            options.max_embedded_gps_sets <= 0
            or embedded_sets_used < options.max_embedded_gps_sets
        )
        record = _build_set_record(
            bucket,
            unsorted_prefix,
            relative_set_path,
            members,
            options=options,
            parse_embedded_gps_content=embedded_allowed,
        )
        embedded_summary = record["extracted_metadata"].get("embedded_gps_summary")
        if (
            isinstance(embedded_summary, dict)
            and int(embedded_summary.get("media_file_count") or 0) > 0
        ):
            embedded_sets_used += 1
        records.append(record)
    return records


def is_intake_object(payload: Mapping[str, Any]) -> bool:
    """Return whether an S3 inventory payload is a meaningful intake object.

    Args:
        payload: Raw S3 object inventory entry.

    Returns:
        ``True`` when the entry has a non-empty key and is not a placeholder.
    """
    key = payload.get("Key")
    return _is_scannable_s3_object_key(key) and not _is_nextcloud_temporary_file(str(key))
