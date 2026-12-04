/** Own TiTiler-backed public catalog raster source and layer specifications. */

import type {
  Map as MapLibreMap,
  RasterLayerSpecification,
  RasterSourceSpecification,
} from "maplibre-gl";

import type { Dataset } from "./types";

/** Continue requesting native imagery beyond MapLibre's default source zoom of 22. */
export const MAX_CATALOG_RASTER_ZOOM = 24;

/** Build the raster source for one TiTiler-backed catalog dataset. */
export function catalogRasterSource(dataset: Dataset): RasterSourceSpecification {
  return {
    type: "raster",
    tiles: [dataset.tileUrl],
    tileSize: 256,
    maxzoom: MAX_CATALOG_RASTER_ZOOM,
    attribution: "IHV imagery · TiTiler",
    ...(Array.isArray(dataset.feature.bbox) ? { bounds: dataset.feature.bbox } : {}),
  };
}

/** Build the raster layer that renders every visible catalog dataset fully opaque. */
export function catalogRasterLayer(dataset: Dataset): RasterLayerSpecification {
  return {
    id: dataset.layerId,
    type: "raster",
    source: dataset.layerId,
    paint: {
      "raster-opacity": 1,
      "raster-fade-duration": 0,
    },
  };
}

type CatalogRasterMap = Pick<
  MapLibreMap,
  "getLayer" | "setLayoutProperty" | "setPaintProperty"
>;

type CatalogRasterState = {
  isVisible: (layerId: string) => boolean;
  opacity: (layerId: string) => number;
  selectedDate: string | null;
};

/**
 * Show each enabled, visible catalog raster of the selected date at its opacity.
 *
 * A basemap switch removes the rasters until the new style loads, so absent layers are skipped.
 */
export function applyCatalogRasterState(
  map: CatalogRasterMap,
  datasets: readonly Pick<Dataset, "layerId" | "enabled" | "date">[],
  { isVisible, opacity, selectedDate }: CatalogRasterState,
): void {
  for (const dataset of datasets) {
    if (!map.getLayer(dataset.layerId)) continue;
    const shown =
      dataset.enabled &&
      isVisible(dataset.layerId) &&
      (!selectedDate || dataset.date === selectedDate);
    map.setLayoutProperty(dataset.layerId, "visibility", shown ? "visible" : "none");
    map.setPaintProperty(dataset.layerId, "raster-opacity", opacity(dataset.layerId) / 100);
  }
}
