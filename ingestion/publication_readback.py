"""Verify published survey catalog assets and rendered map tiles.

Survey admission and recovery publication share this readback operation. Durable journals,
verified promotion, retry policy and catalog registration stay with their workflow owners.
"""

from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def published_map_readback(product: Mapping[str, Any], titiler_url: str) -> dict[str, Any]:
    """Require the registered STAC identity and an actual nonempty NDVI or RGB tile.

    Args:
        product: Planned dataset identity, public asset URI and modality. An optional
            map sample point must be a finite coordinate list within the catalog bbox.
        titiler_url: Base URL used to render the selected WebMercator tile.

    Returns:
        Passed status, dataset ID, exact tile URL and SHA-256 of the returned PNG bytes.

    Raises:
        RuntimeError: If the expected catalog asset or visible tile is unavailable.
        ValueError: If a supplied sample point is invalid, or catalog JSON is malformed.
        OSError: If HTTP access or PNG decoding fails.
        KeyError: If required product or catalog fields are absent.
    """
    origin = os.environ.get(
        "MAP_STAC_API_URL", "http://map-stac-api.ihv-cenic.svc:8080"
    ).rstrip("/")
    request = Request(
        origin + "/search",
        data=json.dumps({"ids": [product["dataset_id"]], "limit": 2}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        catalog = json.loads(response.read(4 * 1024 * 1024))
    features = catalog.get("features", [])
    if (
        len(features) != 1
        or features[0]["id"] != product["dataset_id"]
        or not any(
            asset.get("href") == product["public_asset_uri"]
            for asset in features[0].get("assets", {}).values()
        )
    ):
        raise RuntimeError("Published area is not visible in STAC")
    west, south, east, north = features[0]["bbox"][:4]
    longitude, latitude = (west + east) / 2, (south + north) / 2
    sample = product.get("map_sample_point")
    if sample is not None:
        if (
            not isinstance(sample, list)
            or len(sample) != 2
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in sample)
            or not west <= sample[0] <= east
            or not south <= sample[1] <= north
        ):
            raise ValueError("Published map sample point is invalid")
        longitude, latitude = sample
    zoom = 17
    x = int((longitude + 180) / 360 * 2**zoom)
    y = int((1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * 2**zoom)
    query = {"url": str(product["public_asset_uri"])}
    if product["modality"] == "multispectral_orthomosaic":
        query.update(expression="(b3-b1)/(b3+b1)", rescale="-1,1", colormap_name="rdylgn")
    tile_path = f"/cog/tiles/WebMercatorQuad/{zoom}/{x}/{y}.png"
    tile = titiler_url.rstrip("/") + tile_path + "?" + urlencode(query)
    with urlopen(tile, timeout=60) as response:
        body = response.read(4 * 1024 * 1024)
    from PIL import Image

    with Image.open(BytesIO(body)) as image:
        if image.convert("RGBA").getchannel("A").getextrema()[1] == 0:
            raise RuntimeError("Published map tile has no visible pixels")
    return {
        "status": "passed",
        "dataset_id": product["dataset_id"],
        "tile_url": tile,
        "png_sha256": sha256(body).hexdigest(),
    }


__all__ = ["published_map_readback"]
