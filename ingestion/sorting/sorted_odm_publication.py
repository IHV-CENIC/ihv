"""Verify public ODM COGs and recover their spatial metadata for catalog registration.

Sorted ODM registration uses these helpers after an explicit COG-publication contract exists.
They keep network and GDAL concerns separate from report planning in
:mod:`ingestion.sorting.sorted_odm_planning` and catalog registration in
:mod:`ingestion.sorting.sorted_odm_registration`.
"""

from __future__ import annotations

import copy
import json
import subprocess
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from GIS.kmz.kml_polygon_geometry import coordinate_bounds
from common.values.text_values import stripped_text as _stripped_text

PublicAssetProbe = Callable[[str], bool]
PublicSpatialMetadataResolver = Callable[[str], Mapping[str, Any] | None]


def public_asset_is_available(uri: str) -> bool:
    """Return whether an expected public COG URL responds successfully to ``HEAD``.

    Args:
        uri: Public HTTPS COG URL to probe.

    Returns:
        ``True`` for a successful 2xx response; otherwise ``False``.
    """

    request = Request(uri, method="HEAD")
    try:
        with urlopen(request, timeout=30) as response:
            return 200 <= response.status < 300
    except OSError:
        return False


def public_cog_spatial_metadata(uri: str) -> dict[str, Any] | None:
    """Read WGS84 geometry and bounding box from a publicly reachable COG.

    Args:
        uri: Public HTTPS COG URL that GDAL can open through ``/vsicurl/``.

    Returns:
        A mapping with ``bbox`` and GeoJSON ``footprint`` keys, or ``None`` when GDAL cannot
        obtain a usable WGS84 polygon.
    """

    try:
        result = subprocess.run(
            ["gdalinfo", "-json", f"/vsicurl/{uri}"],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        info = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    extent = info.get("wgs84Extent")
    if not isinstance(extent, Mapping) or extent.get("type") != "Polygon":
        return None
    geometry = copy.deepcopy(dict(extent))
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or not coordinates or not coordinates[0]:
        return None
    raw_points = coordinates[0]
    try:
        points = [(float(point[0]), float(point[1])) for point in raw_points]
    except (IndexError, TypeError, ValueError):
        return None
    return {"bbox": list(coordinate_bounds(points)), "footprint": geometry}


def verify_public_cog(public_uri: str, titiler_url: str) -> dict[str, Any]:
    """Return public range, spatial, and TiTiler verification evidence for one COG.

    Args:
        public_uri: Public orthomosaic object URL.
        titiler_url: TiTiler origin used for COG metadata inspection.

    Returns:
        Stable verification evidence with ``verified`` or ``pending`` status.
    """

    range_read = _range_read(public_uri)
    if not range_read["ok"]:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_range_read_failed",
            "status": "pending",
        }
    titiler_info = _titiler_cog_info(public_uri, titiler_url)
    if titiler_info is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "titiler_cog_info_failed",
            "status": "pending",
        }
    spatial_metadata = public_cog_spatial_metadata(public_uri)
    if spatial_metadata is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_spatial_inspection_failed",
            "status": "pending",
            "titiler_info": titiler_info,
        }
    return {
        "public_asset_uri": public_uri,
        "range_read": range_read,
        "spatial_metadata": dict(spatial_metadata),
        "status": "verified",
        "titiler_info": titiler_info,
    }


def _range_read(public_uri: str) -> dict[str, Any]:
    """Read the first COG bytes through HTTP range semantics without a full download.

    Args:
        public_uri: Public orthomosaic object URL.

    Returns:
        HTTP status, range header, byte count, and range-read success flag.
    """

    request = Request(public_uri, headers={"Range": "bytes=0-16383"}, method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            body = response.read(16384)
            content_range = response.headers.get("Content-Range", "")
            is_range_response = response.status == 206 and bool(content_range)
            return {
                "bytes_read": len(body),
                "content_range": content_range,
                "http_status": response.status,
                "ok": is_range_response and bool(body),
            }
    except OSError as exc:
        return {"error": type(exc).__name__, "ok": False}


def _titiler_cog_info(public_uri: str, titiler_url: str) -> dict[str, Any] | None:
    """Return TiTiler COG metadata when the published asset is inspectable.

    Args:
        public_uri: Public orthomosaic object URL.
        titiler_url: TiTiler origin used for COG metadata inspection.

    Returns:
        Parsed metadata object, or ``None`` when TiTiler cannot inspect the asset.
    """

    query = urlencode({"url": public_uri})
    request = Request(f"{titiler_url.rstrip('/')}/cog/info?{query}", method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            if not 200 <= response.status < 300:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            return dict(payload) if isinstance(payload, Mapping) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def hydrate_missing_spatial_metadata(
    report: dict[str, Any],
    probe: PublicAssetProbe,
    resolver: PublicSpatialMetadataResolver,
) -> None:
    """Fill missing source and product geometry from verified public COGs.

    Args:
        report: Mutable selected-set ODM report with source sets and orthomosaic products.
        probe: Predicate that confirms a public COG is reachable.
        resolver: Function that reads ``bbox`` and ``footprint`` metadata from a public COG.

    Side Effects:
        Updates missing product and source-set spatial fields in ``report`` in place.
    """

    sets_by_id = {
        _stripped_text(item.get("set_id")): item
        for item in report.get("sets", [])
        if isinstance(item, dict)
    }
    for product in report.get("orthomosaic_products", []):
        if not isinstance(product, dict):
            continue
        uri = _stripped_text(product.get("public_asset_uri"))
        if not uri or not probe(uri):
            continue
        spatial = resolver(uri)
        if not spatial:
            continue
        if not product.get("bbox"):
            product["bbox"] = copy.deepcopy(spatial.get("bbox"))
        if not product.get("geometry"):
            product["geometry"] = copy.deepcopy(spatial.get("footprint"))
        source_set = sets_by_id.get(_stripped_text(product.get("source_set_id")))
        if source_set is None:
            continue
        extracted = source_set.setdefault("extracted_metadata", {})
        if not isinstance(extracted, dict):
            continue
        geometry = extracted.setdefault("capture_geometry", {})
        if not isinstance(geometry, dict):
            continue
        geometry.setdefault("bbox", copy.deepcopy(spatial.get("bbox")))
        geometry.setdefault("footprint", copy.deepcopy(spatial.get("footprint")))


__all__ = [
    "PublicAssetProbe",
    "PublicSpatialMetadataResolver",
    "hydrate_missing_spatial_metadata",
    "public_asset_is_available",
    "public_cog_spatial_metadata",
    "verify_public_cog",
]
