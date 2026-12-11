"""Load processed unsorted-source records from review-action copy reports."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.storage.s3_media_objects import S3MediaObject
from common.io.json_helpers import load_json_object
from storage.s3.s3_object_metadata import normalize_s3_etag


@dataclass(frozen=True)
class ProcessedSourceIndex:
    """Lookup for unsorted source objects already copied into sorted storage."""

    etags_by_key: Mapping[str, frozenset[str]]

    def matches(self, item: S3MediaObject) -> bool:
        """Return whether a discovered unsorted object was already processed."""

        etags = self.etags_by_key.get(item.key)
        return bool(etags and item.etag in etags)


EMPTY_PROCESSED_SOURCE_INDEX = ProcessedSourceIndex(
    etags_by_key={},
)


def load_processed_source_index(copy_report_path: str | None) -> ProcessedSourceIndex:
    """Return successful source objects from a copy/tagging execution report.

    Only operation rows with a source ETag are indexed. Reports without ETags are
    retained for audit history but cannot suppress a discovered object because a
    source key alone does not identify the copied object revision.

    Args:
        copy_report_path: Optional copy/tagging report to inspect.

    Returns:
        Indexed source ETags, or an empty index when no report is configured or present.

    Raises:
        OSError: If the configured report cannot be read.
        ValueError: If the report JSON is not an object.
    """

    if not copy_report_path:
        return EMPTY_PROCESSED_SOURCE_INDEX
    path = Path(copy_report_path)
    if not path.exists():
        return EMPTY_PROCESSED_SOURCE_INDEX
    payload = load_json_object(path)
    etags_by_key: dict[str, set[str]] = {}
    for item in _copied_operations(payload):
        source_key = str(item.get("source_key") or "").strip("/")
        if not source_key:
            continue
        source_etag = normalize_s3_etag(item.get("source_etag"))
        if source_etag:
            etags_by_key.setdefault(source_key, set()).add(source_etag)
    return ProcessedSourceIndex(
        etags_by_key={key: frozenset(values) for key, values in etags_by_key.items()},
    )


def filter_unprocessed_objects(
    objects: Iterable[S3MediaObject],
    processed_sources: ProcessedSourceIndex,
) -> list[S3MediaObject]:
    """Return objects that are not present in the processed-source ledger."""

    return [item for item in objects if not processed_sources.matches(item)]


def _copied_operations(payload: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    """Yield only the operations that actually moved or copied a file.

    A planned or skipped operation left the source untouched, so it does not mark the
    source as processed.
    """

    for item in payload.get("operations") or []:
        if isinstance(item, Mapping) and item.get("status") in {"copied", "moved"}:
            yield item


__all__ = [
    "EMPTY_PROCESSED_SOURCE_INDEX",
    "ProcessedSourceIndex",
    "filter_unprocessed_objects",
    "load_processed_source_index",
]
