"""STAC collection, item, and search helpers for map dataset discovery."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

from map.ingestion.contracts import ALLOWED_ASSET_CLASSES, DatasetRecord, ValidationError

STAC_VERSION = "1.0.0"

ASSET_CLASS_COLLECTIONS = {
    "i360_row_video": "ihv-i360-row-video",
    "drone_rgb_image": "ihv-drone-rgb-imagery",
    "drone_rgb_video": "ihv-drone-rgb-video",
    "drone_multispectral": "ihv-drone-multispectral",
    "sensor_timeseries": "ihv-sensor-timeseries",
    "derived_raster": "ihv-derived-rasters",
    "derived_3d_asset": "ihv-derived-3d-assets",
}

COLLECTION_TITLES = {
    "i360_row_video": "IHV Insta360 Row Video",
    "drone_rgb_image": "IHV Drone RGB Imagery",
    "drone_rgb_video": "IHV Drone RGB Video",
    "drone_multispectral": "IHV Drone Multispectral",
    "sensor_timeseries": "IHV Sensor Time-Series References",
    "derived_raster": "IHV Derived Rasters",
    "derived_3d_asset": "IHV Derived 3D Assets",
}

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
    """Normalized catalog search query shared by local search and stac-fastapi wiring."""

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
        """Build and validate a query from a JSON-like mapping."""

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
            start_time=_optional_str(data["start_time"]),
            end_time=_optional_str(data["end_time"]),
            bbox=bbox,
            block_id=_optional_str(data["block_id"]),
            asset_class=_optional_str(data["asset_class"]),
            modality=_optional_str(data["modality"]),
            source=_optional_str(data["source"]),
            scale=_optional_str(data["scale"]),
            processing_state=_optional_str(data["processing_state"]),
        )


def initial_stac_collections() -> list[dict[str, Any]]:
    """Return the initial STAC collection structure for IHV map asset classes."""

    return [
        _collection(asset_class, collection_id)
        for asset_class, collection_id in ASSET_CLASS_COLLECTIONS.items()
    ]


def stac_collection_id(record: DatasetRecord) -> str:
    """Return the STAC collection ID for a dataset record."""

    return ASSET_CLASS_COLLECTIONS[record.asset_class]


def dataset_to_stac_item(
    record: DatasetRecord,
    *,
    attached_assets: Iterable[Mapping[str, Any]] = (),
    products: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Convert a validated dataset record to a STAC Item-like feature."""

    data = record.to_dict()
    bbox = _normalize_bbox(data.get("bbox"))
    properties = {
        "datetime": _single_datetime(data),
        "start_datetime": data["capture_start"],
        "end_datetime": data["capture_end"],
        "ihv:asset_class": data["asset_class"],
        "ihv:block_id": data.get("block_id"),
        "ihv:dataset_id": data["dataset_id"],
        "ihv:modality": data["modality"],
        "ihv:processing_state": data["processing_state"],
        "ihv:scale": data.get("scale") or infer_scale(record),
        "ihv:source": data["source"],
    }
    optional_fields = (
        "assignment_confidence",
        "device_id",
        "processed_date",
        "route_id",
        "storage_uri",
    )
    for field in optional_fields:
        if data.get(field):
            properties[f"ihv:{field}"] = data[field]

    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "id": record.dataset_id,
        "collection": stac_collection_id(record),
        "bbox": list(bbox) if bbox else None,
        "geometry": _bbox_geometry(bbox),
        "properties": properties,
        "links": _item_links(record),
        "assets": _stac_assets(record, attached_assets, products),
    }


def search_feature_collection(
    records: Iterable[DatasetRecord],
    query: CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a STAC FeatureCollection containing records that match the query."""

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
    """Return whether a dataset record satisfies a catalog search query."""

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


def infer_scale(record: DatasetRecord) -> str:
    """Infer the map scale for a dataset until records carry explicit scale."""

    if record.asset_class == "sensor_timeseries":
        return "point"
    if record.block_id:
        return "block"
    if record.data.get("bbox"):
        return "multi_block"
    return "global"


def _single_datetime(data: Mapping[str, Any]) -> str | None:
    if data["capture_start"] == data["capture_end"]:
        return str(data["capture_start"])
    return None


def _collection(asset_class: str, collection_id: str) -> dict[str, Any]:
    return {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": collection_id,
        "title": COLLECTION_TITLES[asset_class],
        "description": f"Catalog collection for {COLLECTION_TITLES[asset_class]}.",
        "license": "proprietary",
        "extent": {
            "spatial": {"bbox": [[-180.0, -90.0, 180.0, 90.0]]},
            "temporal": {"interval": [[None, None]]},
        },
        "links": [],
        "summaries": {"ihv:asset_class": [asset_class]},
    }


def _item_links(record: DatasetRecord) -> list[dict[str, str]]:
    collection_id = stac_collection_id(record)
    return [
        {
            "rel": "collection",
            "type": "application/json",
            "href": f"../collections/{collection_id}.json",
        }
    ]


def _stac_assets(
    record: DatasetRecord,
    attached_assets: Iterable[Mapping[str, Any]],
    products: Iterable[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    assets = {
        "data": {
            "href": str(record.data["storage_uri"]),
            "roles": ["data"],
            "title": "Dataset storage URI",
        }
    }
    for attached_asset in attached_assets:
        asset_id = str(attached_asset["asset_id"])
        assets[asset_id] = {
            "href": str(attached_asset["asset_uri"]),
            "roles": [str(attached_asset.get("role", "data"))],
            "title": asset_id,
        }
    for product in products:
        product_name = str(product["product_name"])
        assets[product_name] = {
            "href": str(product["asset_uri"]),
            "roles": ["derived"],
            "title": product_name,
        }
    return assets


def _bbox_geometry(bbox: tuple[float, float, float, float] | None) -> dict[str, Any] | None:
    if bbox is None:
        return None
    minx, miny, maxx, maxy = bbox
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [minx, miny],
                [maxx, miny],
                [maxx, maxy],
                [minx, maxy],
                [minx, miny],
            ]
        ],
    }


def _time_ranges_overlap(record: DatasetRecord, query: CatalogSearchQuery) -> bool:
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
    left_minx, left_miny, left_maxx, left_maxy = left
    right_minx, right_miny, right_maxx, right_maxy = right
    return not (
        left_maxx < right_minx
        or right_maxx < left_minx
        or left_maxy < right_miny
        or right_maxy < left_miny
    )


def _normalize_bbox(value: Any) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    if not isinstance(value, list | tuple) or len(value) != 4:
        raise ValidationError("bbox must be null or a four-number list")
    bbox = tuple(float(item) for item in value)
    minx, miny, maxx, maxy = bbox
    if minx > maxx or miny > maxy:
        raise ValidationError("bbox min values must be less than or equal to max values")
    return bbox


def _parse_time(value: str, field: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} must be an ISO-8601 timestamp") from exc


def _query(query: CatalogSearchQuery | Mapping[str, Any] | None) -> CatalogSearchQuery:
    if query is None:
        return CatalogSearchQuery()
    if isinstance(query, CatalogSearchQuery):
        return query
    return CatalogSearchQuery.from_mapping(query)


def _query_payload(query: CatalogSearchQuery) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field in CATALOG_SEARCH_FIELDS:
        value = getattr(query, field)
        if value is not None:
            payload[field] = list(value) if field == "bbox" else value
    return payload


def _optional_str(value: Any) -> str | None:
    return str(value) if value is not None else None
