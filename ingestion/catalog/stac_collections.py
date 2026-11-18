"""Define the initial STAC collections and dataset-to-collection mapping."""

from __future__ import annotations

from typing import Any as _Any

from ingestion.catalog.dataset_contracts import DatasetRecord as _DatasetRecord

STAC_VERSION = "1.0.0"

_ASSET_CLASS_COLLECTIONS = {
    "i360_row_video": "ihv-i360-row-video",
    "drone_rgb_image": "ihv-drone-rgb-imagery",
    "drone_rgb_video": "ihv-drone-rgb-video",
    "drone_multispectral": "ihv-drone-multispectral",
    "sensor_timeseries": "ihv-sensor-timeseries",
    "derived_raster": "ihv-derived-rasters",
    "derived_3d_asset": "ihv-derived-3d-assets",
}

_COLLECTION_TITLES = {
    "i360_row_video": "IHV Insta360 Row Video",
    "drone_rgb_image": "IHV Drone RGB Imagery",
    "drone_rgb_video": "IHV Drone RGB Video",
    "drone_multispectral": "IHV Drone Multispectral",
    "sensor_timeseries": "IHV Sensor Time-Series References",
    "derived_raster": "IHV Derived Rasters",
    "derived_3d_asset": "IHV Derived 3D Assets",
}


def initial_stac_collections() -> list[dict[str, _Any]]:
    """Return the initial STAC collection structure for IHV map asset classes."""

    return [
        _collection(asset_class, collection_id)
        for asset_class, collection_id in _ASSET_CLASS_COLLECTIONS.items()
    ]


def stac_collection_id(record: _DatasetRecord) -> str:
    """Return the STAC collection ID for a dataset record."""

    return _ASSET_CLASS_COLLECTIONS[record.asset_class]


def _collection(asset_class: str, collection_id: str) -> dict[str, _Any]:
    """Build one STAC collection payload for an asset class."""

    return {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": collection_id,
        "title": _COLLECTION_TITLES[asset_class],
        "description": f"Catalog collection for {_COLLECTION_TITLES[asset_class]}.",
        "license": "proprietary",
        "extent": {
            "spatial": {"bbox": [[-180.0, -90.0, 180.0, 90.0]]},
            "temporal": {"interval": [[None, None]]},
        },
        "links": [],
        "summaries": {"ihv:asset_class": [asset_class]},
    }


__all__ = ["STAC_VERSION", "initial_stac_collections", "stac_collection_id"]
