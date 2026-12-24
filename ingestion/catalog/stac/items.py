"""Serialize validated map datasets as browser-loadable STAC items."""

from __future__ import annotations

from ingestion.spatial.spatial_boundary_labels import route_boundary_alias, block_alias

from collections.abc import Iterable as _Iterable
from collections.abc import Mapping as _Mapping
from typing import Any as _Any
from urllib.parse import urlsplit as _urlsplit

from ingestion.spatial.bbox_helpers import normalize_bbox as _normalize_bbox
from ingestion.catalog.dataset_contracts import DatasetRecord as _DatasetRecord
from ingestion.catalog.stac.collection_definitions import (
    STAC_VERSION as _STAC_VERSION,
    stac_collection_id as _stac_collection_id,
)


def dataset_to_stac_item(
    record: _DatasetRecord,
    *,
    attached_assets: _Iterable[_Mapping[str, _Any]] = (),
    products: _Iterable[_Mapping[str, _Any]] = (),
) -> dict[str, _Any]:
    """Convert a validated dataset record to a STAC Item-like feature.

    Args:
        record: Validated map dataset to serialize.
        attached_assets: Additional source or supporting assets associated with the dataset.
        products: Derived product records associated with the dataset.

    Returns:
        STAC Item-like feature with browser-loadable published URLs when available.
    """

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
        "boundary_coverage",
        "derived_from",
        "device_id",
        "i360_embedded_metadata",
        "media_type",
        "processed_date",
        "processing_metadata",
        "public_asset_uri",
        "relocation",
        "reviewed_spatial_scope",
        "route_id",
        "route_boundary_id",
        "storage_uri",
        "source_asset_class",
        "source_metadata",
        "source_set_id",
        "vegetation_index_products",
    )
    for field in optional_fields:
        if data.get(field):
            properties[f"ihv:{field}"] = data[field]
    # Only a derived raster shows the flight path of its source as a property.
    if data.get("capture_path") and record.asset_class == "derived_raster":
        properties["ihv:capture_path"] = data["capture_path"]

    if data.get("block_id"):
        properties["ihv:block_alias"] = block_alias(str(data["block_id"]))
    if data.get("route_boundary_id"):
        properties["ihv:route_alias"] = route_boundary_alias(str(data["route_boundary_id"]))

    collection_id = _stac_collection_id(record)
    return {
        "type": "Feature",
        "stac_version": _STAC_VERSION,
        "id": record.dataset_id,
        "collection": collection_id,
        "bbox": list(bbox) if bbox else None,
        "geometry": _stac_geometry(data, bbox),
        "properties": properties,
        "links": _item_links(collection_id),
        "assets": _stac_assets(record, attached_assets, products),
    }


def infer_scale(record: _DatasetRecord) -> str:
    """Infer the map scale for a dataset until records carry explicit scale."""

    if record.asset_class == "sensor_timeseries":
        return "point"
    if record.block_id:
        return "block"
    if record.data.get("bbox"):
        return "multi_block"
    return "global"


def _single_datetime(data: _Mapping[str, _Any]) -> str | None:
    """Return a single STAC datetime when capture start and end match."""

    if data["capture_start"] == data["capture_end"]:
        return str(data["capture_start"])
    return None


def _item_links(collection_id: str) -> list[dict[str, str]]:
    """Build item links from the collection ID already selected for the item."""

    return [
        {
            "rel": "collection",
            "type": "application/json",
            "href": f"../collections/{collection_id}.json",
        }
    ]


def _stac_assets(
    record: _DatasetRecord,
    attached_assets: _Iterable[_Mapping[str, _Any]],
    products: _Iterable[_Mapping[str, _Any]],
) -> dict[str, dict[str, _Any]]:
    """Build the STAC asset map for a dataset item."""

    assets = {
        "data": _asset_row(
            _asset_href(record.data["storage_uri"], record.data.get("public_asset_uri")),
            role="data",
            title=_asset_title(record.data.get("public_asset_uri")),
            media_type=record.data.get("media_type"),
        )
    }
    for attached_asset in attached_assets:
        asset_id = str(attached_asset["asset_id"])
        role = str(attached_asset.get("role", "data"))
        asset = _asset_row(
            _asset_href(attached_asset["asset_uri"], attached_asset.get("public_asset_uri")),
            role=role,
            title=asset_id,
            media_type=attached_asset.get("media_type"),
        )
        if role == "boundary-clip":
            boundary_id = str(attached_asset.get("boundary_id") or "").strip()
            boundary_name = str(attached_asset.get("boundary_name") or "").strip()
            boundary_type = str(attached_asset.get("boundary_type") or "").strip()
            if (
                not boundary_id
                or not boundary_name
                or boundary_type not in {"vineyard_block", "ugcs_route_boundary"}
            ):
                raise ValueError("boundary-clip asset requires a typed boundary ID and name")
            asset["ihv:boundary_id"] = boundary_id
            asset["ihv:boundary_name"] = boundary_name
            asset["ihv:boundary_type"] = boundary_type
        assets[asset_id] = asset
    for product in products:
        product_name = str(product["product_name"])
        assets[product_name] = _asset_row(
            _asset_href(product["asset_uri"], product.get("public_asset_uri")),
            role="derived",
            title=product_name,
            media_type=product.get("media_type"),
        )
    return assets


def _asset_href(storage_uri: _Any, public_asset_uri: _Any) -> str:
    """Prefer an explicitly published HTTP(S) URL over an internal storage URI."""

    fallback = str(storage_uri)
    if not public_asset_uri:
        return fallback
    published = str(public_asset_uri)
    if _urlsplit(published).scheme.lower() not in {"http", "https"}:
        raise ValueError("public_asset_uri must use http:// or https://")
    return published


def _asset_title(public_asset_uri: _Any) -> str:
    """Describe whether the primary STAC asset has a browser-loadable URL."""

    return "Published HTTP asset" if public_asset_uri else "Dataset storage URI"


def _asset_row(href: str, *, role: str, title: str, media_type: _Any) -> dict[str, _Any]:
    """Build one STAC asset row with an optional explicit media type."""

    asset: dict[str, _Any] = {"href": href, "roles": [role], "title": title}
    if media_type:
        asset["type"] = str(media_type)
    return asset


def _bbox_geometry(
    bbox: tuple[float, float, float, float] | None,
) -> dict[str, _Any] | None:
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
    data: _Mapping[str, _Any],
    bbox: tuple[float, float, float, float] | None,
) -> dict[str, _Any] | None:
    """Return explicit dataset geometry when available, otherwise derive from bbox."""

    geometry = data.get("geometry")
    if isinstance(geometry, _Mapping):
        return dict(geometry)
    return _bbox_geometry(bbox)


__all__ = ["dataset_to_stac_item", "infer_scale"]
