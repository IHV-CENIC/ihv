"""Verify public ODM COGs and recover their spatial metadata for catalog registration.

Sorted ODM registration uses these helpers after an explicit COG-publication contract exists.
They keep network and GDAL concerns separate from report planning in
:mod:`map.ingestion.sorted_odm_planning` and catalog registration in
:mod:`map.ingestion.sorted_odm_registration`.
"""

from __future__ import annotations

import copy
import json
import subprocess
from collections.abc import Callable, Mapping
from typing import Any
from urllib.request import Request, urlopen

from map.ingestion.value_helpers import stripped_text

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
    points = coordinates[0]
    try:
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
    except (IndexError, TypeError, ValueError):
        return None
    return {"bbox": [min(xs), min(ys), max(xs), max(ys)], "footprint": geometry}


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
        stripped_text(item.get("set_id")): item
        for item in report.get("sets", [])
        if isinstance(item, dict)
    }
    for product in report.get("orthomosaic_products", []):
        if not isinstance(product, dict):
            continue
        uri = stripped_text(product.get("public_asset_uri"))
        if not uri or not probe(uri):
            continue
        spatial = resolver(uri)
        if not spatial:
            continue
        if not product.get("bbox"):
            product["bbox"] = copy.deepcopy(spatial.get("bbox"))
        if not product.get("geometry"):
            product["geometry"] = copy.deepcopy(spatial.get("footprint"))
        source_set = sets_by_id.get(stripped_text(product.get("source_set_id")))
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
]
