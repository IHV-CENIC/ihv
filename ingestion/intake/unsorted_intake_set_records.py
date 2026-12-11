"""Assemble one fully enriched unsorted-intake set record.

This coordinator joins the direct file-enrichment and capture-analysis owners
into the stable report envelope. Grouping and bounded batch iteration remain in
:mod:`ingestion.intake.unsorted_intake_sets`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ingestion.storage.object_grouping import latest_timestamp as _latest_timestamp
from ingestion.storage.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.intake.unsorted_intake_set_record_analysis import (
    analyze_set_record as _analyze_set_record,
)
from ingestion.intake.unsorted_intake_set_record_files import (
    build_set_files as _build_set_files,
)

if TYPE_CHECKING:
    from ingestion.media.media_set_record_options import SetRecordOptions


def build_set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[_S3MediaObject],
    *,
    options: SetRecordOptions,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Assemble one unsorted media set record from its direct owner payloads.

    Args:
        bucket: S3 bucket containing the unsorted source objects.
        unsorted_prefix: Source prefix used to retain the set's original location.
        relative_set_path: Grouped capture-set path relative to ``unsorted_prefix``.
        members: S3 objects belonging to the selected set.
        options: Shared set-record settings prepared by the intake report owner.
        parse_embedded_gps_content: Whether this set is within the bounded embedded-GPS budget.

    Returns:
        A complete report record with enriched files, derived metadata, and a
        sorting candidate.
    """

    members = sorted(members, key=lambda item: item.key)
    files = _build_set_files(
        bucket,
        members,
        relative_set_path=relative_set_path,
        options=options,
        parse_embedded_gps_content=parse_embedded_gps_content,
    )
    analysis = _analyze_set_record(
        bucket,
        relative_set_path,
        members,
        files,
        options=options,
    )
    set_prefix = "/".join(
        part for part in (unsorted_prefix, relative_set_path.strip("/")) if part
    )
    return {
        "set_id": analysis.set_id,
        "bucket": bucket,
        "set_prefix": set_prefix,
        "relative_set_path": relative_set_path,
        "object_count": len(members),
        "total_size": sum(member.size for member in members),
        "latest_modified": _latest_timestamp(members, lambda item: item.last_modified),
        "sample_keys": [member.key for member in members[: options.sample_limit]],
        "classification": analysis.classification,
        "extracted_metadata": analysis.extracted_metadata,
        "sorting_candidate": analysis.sorting_candidate,
        "files": files,
    }


__all__ = ["build_set_record"]
