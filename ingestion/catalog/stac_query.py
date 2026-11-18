"""Normalize and serialize the local catalog's STAC-style search contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from ingestion.spatial.bbox_helpers import normalize_bbox
from ingestion.catalog.dataset_contracts import ALLOWED_ASSET_CLASSES
from ingestion.contracts.validation import ValidationError
from common.values.text_values import optional_str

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
                Unknown field names are listed in lexical order.
        """

        unknown = set(payload).difference(CATALOG_SEARCH_FIELDS)
        if unknown:
            unknown_fields = ", ".join(sorted(unknown))
            raise ValidationError(f"unknown catalog search fields: {unknown_fields}")
        data = {field: payload.get(field) for field in CATALOG_SEARCH_FIELDS}
        bbox = normalize_catalog_bbox(data["bbox"])
        for field in ("start_time", "end_time"):
            if data[field] is not None:
                parse_catalog_time(str(data[field]), field)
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


def normalize_catalog_query(
    query: CatalogSearchQuery | Mapping[str, Any] | None,
) -> CatalogSearchQuery:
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


def normalize_catalog_bbox(value: Any) -> tuple[float, float, float, float] | None:
    """Validate and normalize a bounding-box payload.

    Args:
        value: Raw bbox payload from a record or query.

    Returns:
        Normalized bbox tuple, or ``None`` when no bbox was supplied.

    Raises:
        ValidationError: If the bbox is not a four-number sequence or has inverted bounds.
    """

    try:
        return normalize_bbox(value, validate_bounds=True)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def parse_catalog_time(value: str, field: str) -> datetime:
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


def query_payload(query: CatalogSearchQuery) -> dict[str, Any]:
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


__all__ = [
    "CATALOG_SEARCH_FIELDS",
    "CatalogSearchQuery",
    "normalize_catalog_bbox",
    "normalize_catalog_query",
    "parse_catalog_time",
    "query_payload",
]
