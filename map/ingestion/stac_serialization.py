"""STAC collection and item serialization helpers for map ingestion."""

from __future__ import annotations

from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from map.ingestion.bbox_helpers import normalize_bbox
from map.ingestion.dataset_contracts import DatasetRecord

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
    bbox = normalize_bbox(data.get("bbox"))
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
        "derived_from",
        "device_id",
        "i360_embedded_metadata",
        "media_type",
        "processed_date",
        "processing_metadata",
        "public_asset_uri",
        "route_id",
        "storage_uri",
        "source_asset_class",
        "source_metadata",
        "source_set_id",
        "vegetation_index_products",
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
        "geometry": _stac_geometry(data, bbox),
        "properties": properties,
        "links": _item_links(record),
        "assets": _stac_assets(record, attached_assets, products),
    }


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
    """Return a single STAC datetime when capture start and end match."""
    if data["capture_start"] == data["capture_end"]:
        return str(data["capture_start"])
    return None


def _collection(asset_class: str, collection_id: str) -> dict[str, Any]:
    """Build one STAC collection payload for an asset class."""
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
    """Build the minimal link set for a STAC item."""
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
    """Build the STAC asset map for a dataset item."""
    assets = {
        "data": {
            "href": _asset_href(
                record.data["storage_uri"], record.data.get("public_asset_uri")
            ),
            "roles": ["data"],
            "title": _asset_title(record.data.get("public_asset_uri")),
        }
    }
    _set_media_type(assets["data"], record.data.get("media_type"))
    for attached_asset in attached_assets:
        asset_id = str(attached_asset["asset_id"])
        assets[asset_id] = {
            "href": _asset_href(
                attached_asset["asset_uri"], attached_asset.get("public_asset_uri")
            ),
            "roles": [str(attached_asset.get("role", "data"))],
            "title": asset_id,
        }
        _set_media_type(assets[asset_id], attached_asset.get("media_type"))
    for product in products:
        product_name = str(product["product_name"])
        assets[product_name] = {
            "href": _asset_href(product["asset_uri"], product.get("public_asset_uri")),
            "roles": ["derived"],
            "title": product_name,
        }
        _set_media_type(assets[product_name], product.get("media_type"))
    return assets


def _asset_href(storage_uri: Any, public_asset_uri: Any) -> str:
    """Prefer an explicitly published HTTP(S) URL over an internal storage URI."""
    fallback = str(storage_uri)
    if not public_asset_uri:
        return fallback
    published = str(public_asset_uri)
    if urlsplit(published).scheme.lower() not in {"http", "https"}:
        raise ValueError("public_asset_uri must use http:// or https://")
    return published


def _asset_title(public_asset_uri: Any) -> str:
    """Describe whether the primary STAC asset has a browser-loadable URL."""
    return "Published HTTP asset" if public_asset_uri else "Dataset storage URI"


def _set_media_type(asset: dict[str, Any], media_type: Any) -> None:
    """Add an explicit STAC media type when the catalog record provides one."""
    if media_type:
        asset["type"] = str(media_type)


def _bbox_geometry(bbox: tuple[float, float, float, float] | None) -> dict[str, Any] | None:
    """Convert a bounding box into polygon geometry."""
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


def _stac_geometry(
    data: Mapping[str, Any], bbox: tuple[float, float, float, float] | None
) -> dict[str, Any] | None:
    """Return explicit dataset geometry when available, otherwise derive from bbox."""
    geometry = data.get("geometry")
    if isinstance(geometry, Mapping):
        return dict(geometry)
    return _bbox_geometry(bbox)
