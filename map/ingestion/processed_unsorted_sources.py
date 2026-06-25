"""Load processed unsorted-source records from review-action copy reports."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.s3_scanner import SortedMediaObject


@dataclass(frozen=True)
class ProcessedSourceIndex:
    """Lookup for unsorted source objects already copied into sorted storage."""

    legacy_keys: frozenset[str]
    etags_by_key: Mapping[str, frozenset[str]]

    def matches(self, item: SortedMediaObject) -> bool:
        """Return whether a discovered unsorted object was already processed."""

        if item.key in self.legacy_keys:
            return True
        etags = self.etags_by_key.get(item.key)
        return bool(etags and item.etag in etags)


EMPTY_PROCESSED_SOURCE_INDEX = ProcessedSourceIndex(
    legacy_keys=frozenset(),
    etags_by_key={},
)


def load_processed_source_index(copy_report_path: str | None) -> ProcessedSourceIndex:
    """Return successful source objects from a copy/tagging execution report.

    Older copy reports did not record source ETags in operation rows, so those
    entries fall back to source-key matching. New rows include ETags and only
    suppress the exact object revision that was copied.
    """

    if not copy_report_path:
        return EMPTY_PROCESSED_SOURCE_INDEX
    path = Path(copy_report_path)
    if not path.exists():
        return EMPTY_PROCESSED_SOURCE_INDEX
    payload = json.loads(path.read_text(encoding="utf-8"))
    legacy_keys: set[str] = set()
    etags_by_key: dict[str, set[str]] = {}
    for item in _copied_operations(payload):
        source_key = str(item.get("source_key") or "").strip("/")
        if not source_key:
            continue
        source_etag = _clean_etag(item.get("source_etag"))
        if source_etag:
            etags_by_key.setdefault(source_key, set()).add(source_etag)
        else:
            legacy_keys.add(source_key)
    return ProcessedSourceIndex(
        legacy_keys=frozenset(legacy_keys),
        etags_by_key={key: frozenset(values) for key, values in etags_by_key.items()},
    )


def filter_unprocessed_objects(
    objects: Iterable[SortedMediaObject],
    processed_sources: ProcessedSourceIndex,
) -> list[SortedMediaObject]:
    """Return objects that are not present in the processed-source ledger."""

    return [item for item in objects if not processed_sources.matches(item)]


def _copied_operations(payload: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    for item in payload.get("operations") or []:
        if isinstance(item, Mapping) and item.get("status") in {"copied", "moved"}:
            yield item


def _clean_etag(value: object) -> str:
    return str(value or "").strip().strip('"')


__all__ = [
    "EMPTY_PROCESSED_SOURCE_INDEX",
    "ProcessedSourceIndex",
    "filter_unprocessed_objects",
    "load_processed_source_index",
]
