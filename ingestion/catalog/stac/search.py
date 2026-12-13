"""Expose local STAC search operations for map dataset discovery.

Record validation and STAC serialization remain owned by their focused modules and are private
implementation dependencies here.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ingestion.catalog.dataset_contracts import DatasetRecord as _DatasetRecord
from ingestion.catalog.stac.collection_definitions import STAC_VERSION as _STAC_VERSION
from ingestion.catalog.stac.items import (
    dataset_to_stac_item as _dataset_to_stac_item,
    infer_scale as _infer_scale,
)
from ingestion.catalog.stac.query import (
    CatalogSearchQuery as _CatalogSearchQuery,
    normalize_catalog_bbox as _normalize_catalog_bbox,
    normalize_catalog_query as _normalize_catalog_query,
    parse_catalog_time as _parse_catalog_time,
    query_payload as _query_payload,
)


def search_feature_collection(
    records: Iterable[_DatasetRecord],
    query: _CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a STAC FeatureCollection containing records that match the query.

    Args:
        records: Dataset records to evaluate against the query.
        query: Optional normalized or raw query payload.

    Returns:
        STAC FeatureCollection payload for the matching records.
    """

    normalized_query = _normalize_catalog_query(query)
    features = [
        _dataset_to_stac_item(record)
        for record in sorted(records, key=lambda item: item.dataset_id)
        if matches_catalog_query(record, normalized_query)
    ]
    return {
        "type": "FeatureCollection",
        "stac_version": _STAC_VERSION,
        "numberMatched": len(features),
        "numberReturned": len(features),
        "features": features,
        "query": _query_payload(normalized_query),
    }


def matches_catalog_query(record: _DatasetRecord, query: _CatalogSearchQuery) -> bool:
    """Return whether a dataset record satisfies a catalog search query.

    Args:
        record: Dataset record to test.
        query: Normalized search query to evaluate.

    Returns:
        ``True`` when the record satisfies all provided filters.
        Reads leave record data intact.
    """

    data = record.data
    checks = (
        ("block_id", record.block_id),
        ("asset_class", record.asset_class),
        ("modality", data.get("modality")),
        ("source", record.source),
        ("scale", data.get("scale") or _infer_scale(record)),
        ("processing_state", record.processing_state),
    )
    for field, record_value in checks:
        query_value = getattr(query, field)
        if query_value is not None and record_value != query_value:
            return False
    if query.start_time or query.end_time:
        if not _time_ranges_overlap(record, query):
            return False
    if query.bbox is not None:
        record_bbox = _normalize_catalog_bbox(data.get("bbox"))
        if record_bbox is None or not _bboxes_intersect(record_bbox, query.bbox):
            return False
    return True


def _time_ranges_overlap(record: _DatasetRecord, query: _CatalogSearchQuery) -> bool:
    """Return whether a record capture range overlaps a query time window.

    Args:
        record: Dataset record to test.
        query: Search query containing optional time filters.

    Returns:
        ``True`` when the record overlaps the requested time window.
    """

    record_start = _parse_catalog_time(str(record.data["capture_start"]), "capture_start")
    record_end = _parse_catalog_time(str(record.data["capture_end"]), "capture_end")
    query_start = (
        _parse_catalog_time(query.start_time, "start_time") if query.start_time else None
    )
    query_end = _parse_catalog_time(query.end_time, "end_time") if query.end_time else None
    if query_start is not None and record_end < query_start:
        return False
    if query_end is not None and record_start > query_end:
        return False
    return True


def _bboxes_intersect(
    left: tuple[float, float, float, float],
    right: tuple[float, float, float, float],
) -> bool:
    """Return whether two bounding boxes intersect.

    Args:
        left: First bounding box.
        right: Second bounding box.

    Returns:
        ``True`` when the bounding boxes overlap.
    """

    left_minx, left_miny, left_maxx, left_maxy = left
    right_minx, right_miny, right_maxx, right_maxy = right
    return not (
        left_maxx < right_minx
        or right_maxx < left_minx
        or left_maxy < right_miny
        or right_maxy < left_miny
    )


__all__ = ["matches_catalog_query", "search_feature_collection"]
