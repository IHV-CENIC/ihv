/** Build small STAC raster items for tests of the catalog records and the map controls. */

import type { MapFeature, RasterAsset } from "@/types";

export const COG_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized";

/** Return one cloud-optimized GeoTIFF data asset with a stable example URL. */
export function cog(name: string, extra: Partial<RasterAsset> = {}): RasterAsset {
  return {
    href: `https://example.org/${name}.tif`,
    type: COG_TYPE,
    roles: ["data"],
    ...extra,
  };
}

/** Return one data asset clipped to a vineyard block. */
export function blockClip(name: string, blockName: string, boundaryId = name): RasterAsset {
  return cog(name, {
    roles: ["data", "boundary-clip"],
    "ihv:boundary_id": boundaryId,
    "ihv:boundary_name": blockName,
    "ihv:boundary_type": "vineyard_block",
  });
}

/** Return one STAC item over the example bounding box, captured at 18:00 UTC on July 24. */
export function stacItem(
  id: string | number,
  properties: Record<string, string>,
  assets: Record<string, RasterAsset>,
): MapFeature {
  return {
    type: "Feature",
    id,
    geometry: null,
    bbox: [-122.3, 38.1, -122.2, 38.2],
    properties: { datetime: "2026-07-24T18:00:00Z", ...properties },
    assets,
  };
}
