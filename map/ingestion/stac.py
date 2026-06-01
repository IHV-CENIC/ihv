"""STAC collection, item, and search helpers for map dataset discovery."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

from map.ingestion.bbox_helpers import normalize_bbox as _normalize_bbox_value
from map.ingestion.contracts import ALLOWED_ASSET_CLASSES, DatasetRecord, ValidationError
from map.ingestion.stac_serialization import (
    STAC_VERSION,
    dataset_to_stac_item,
    infer_scale,
    initial_stac_collections as _initial_stac_collections,
    stac_collection_id as _stac_collection_id,
)
from map.ingestion.value_helpers import optional_str

initial_stac_collections = _initial_stac_collections
stac_collection_id = _stac_collection_id

CATALOG_SEARCH_FIELDS = (
    "start_time",
    "end_time",
    "bbox",
    "block_id",
    "asset_class",
    "modality",
    "source",
    "scale",
    "processing_state",
)


@dataclass(frozen=True)
class CatalogSearchQuery:
    """Normalized catalog search query shared by local search and STAC-style APIs.

    Attributes:
        start_time: Inclusive lower bound for capture timestamps.
        end_time: Inclusive upper bound for capture timestamps.
        bbox: Optional spatial filter expressed as ``(minx, miny, maxx, maxy)``.
        block_id: Optional exact block identifier filter.
        asset_class: Optional exact asset-class filter.
        modality: Optional exact modality filter.
        source: Optional exact source filter.
        scale: Optional exact scale filter.
        processing_state: Optional exact processing-state filter.
    """

    start_time: str | None = None
    end_time: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    block_id: str | None = None
    asset_class: str | None = None
    modality: str | None = None
    source: str | None = None
    scale: str | None = None
    processing_state: str | None = None

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "CatalogSearchQuery":
        """Build and validate a query from a JSON-like mapping.

        Args:
            payload: JSON-like mapping containing supported catalog search fields.

        Returns:
            Normalized catalog search query.

        Raises:
            ValidationError: If the payload includes unknown fields or invalid values.
        """

        unknown = set(payload) - set(CATALOG_SEARCH_FIELDS)
        if unknown:
            unknown_fields = ", ".join(sorted(unknown))
            raise ValidationError(f"unknown catalog search fields: {unknown_fields}")
        data = {field: payload.get(field) for field in CATALOG_SEARCH_FIELDS}
        bbox = _normalize_bbox(data["bbox"])
        for field in ("start_time", "end_time"):
            if data[field] is not None:
                _parse_time(str(data[field]), field)
        if (
            data["asset_class"] is not None
            and data["asset_class"] not in ALLOWED_ASSET_CLASSES
        ):
            raise ValidationError("asset_class is not allowed for map catalog search")
        return cls(
            start_time=optional_str(data["start_time"]),
            end_time=optional_str(data["end_time"]),
            bbox=bbox,
            block_id=optional_str(data["block_id"]),
            asset_class=optional_str(data["asset_class"]),
            modality=optional_str(data["modality"]),
            source=optional_str(data["source"]),
            scale=optional_str(data["scale"]),
            processing_state=optional_str(data["processing_state"]),
        )


def search_feature_collection(
    records: Iterable[DatasetRecord],
    query: CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a STAC FeatureCollection containing records that match the query.

    Args:
        records: Dataset records to evaluate against the query.
        query: Optional normalized or raw query payload.

    Returns:
        STAC FeatureCollection payload for the matching records.
    """

    normalized_query = _query(query)
    features = [
        dataset_to_stac_item(record)
        for record in sorted(records, key=lambda item: item.dataset_id)
        if matches_catalog_query(record, normalized_query)
    ]
    return {
        "type": "FeatureCollection",
        "stac_version": STAC_VERSION,
        "numberMatched": len(features),
        "numberReturned": len(features),
        "features": features,
        "query": _query_payload(normalized_query),
    }


def matches_catalog_query(record: DatasetRecord, query: CatalogSearchQuery) -> bool:
    """Return whether a dataset record satisfies a catalog search query.

    Args:
        record: Dataset record to test.
        query: Normalized search query to evaluate.

    Returns:
        ``True`` when the record satisfies all provided filters.
    """

    data = record.to_dict()
    checks = {
        "block_id": record.block_id,
        "asset_class": record.asset_class,
        "modality": data.get("modality"),
        "source": record.source,
        "scale": data.get("scale") or infer_scale(record),
        "processing_state": record.processing_state,
    }
    for field, record_value in checks.items():
        query_value = getattr(query, field)
        if query_value is not None and record_value != query_value:
            return False
    if query.start_time or query.end_time:
        if not _time_ranges_overlap(record, query):
            return False
    if query.bbox is not None:
        record_bbox = _normalize_bbox(data.get("bbox"))
        if record_bbox is None or not _bboxes_intersect(record_bbox, query.bbox):
            return False
    return True


def _time_ranges_overlap(record: DatasetRecord, query: CatalogSearchQuery) -> bool:
    """Return whether a record capture range overlaps a query time window.

    Args:
        record: Dataset record to test.
        query: Search query containing optional time filters.

    Returns:
        ``True`` when the record overlaps the requested time window.
    """

    record_start = _parse_time(str(record.data["capture_start"]), "capture_start")
    record_end = _parse_time(str(record.data["capture_end"]), "capture_end")
    query_start = _parse_time(query.start_time, "start_time") if query.start_time else None
    query_end = _parse_time(query.end_time, "end_time") if query.end_time else None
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


def _normalize_bbox(value: Any) -> tuple[float, float, float, float] | None:
    """Validate and normalize a bounding-box payload.

    Args:
        value: Raw bbox payload from a record or query.

    Returns:
        Normalized bbox tuple, or ``None`` when no bbox was supplied.

    Raises:
        ValidationError: If the bbox is not a four-number sequence or has inverted bounds.
    """

    try:
        return _normalize_bbox_value(value, validate_bounds=True)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _parse_time(value: str, field: str) -> datetime:
    """Parse one ISO-8601 timestamp for catalog validation.

    Args:
        value: Timestamp string to parse.
        field: Field name used in validation errors.

    Returns:
        Parsed timezone-aware or naive datetime value.

    Raises:
        ValidationError: If the timestamp is not valid ISO-8601.
    """

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} must be an ISO-8601 timestamp") from exc


def _query(query: CatalogSearchQuery | Mapping[str, Any] | None) -> CatalogSearchQuery:
    """Normalize raw or missing search input into a query object.

    Args:
        query: Existing query object, raw mapping, or ``None``.

    Returns:
        Normalized catalog search query.
    """

    if query is None:
        return CatalogSearchQuery()
    if isinstance(query, CatalogSearchQuery):
        return query
    return CatalogSearchQuery.from_mapping(query)


def _query_payload(query: CatalogSearchQuery) -> dict[str, Any]:
    """Serialize a normalized query back into a JSON-friendly mapping.

    Args:
        query: Normalized catalog search query.

    Returns:
        JSON-friendly payload containing only populated query fields.
    """

    payload: dict[str, Any] = {}
    for field in CATALOG_SEARCH_FIELDS:
        value = getattr(query, field)
        if value is not None:
            payload[field] = list(value) if field == "bbox" else value
    return payload


