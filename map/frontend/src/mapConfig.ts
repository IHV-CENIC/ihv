/** Shared MapLibre source, basemap, and display configuration for the public map. */

import type * as MapLibre from "maplibre-gl";

import type { Basemap, MapFeature } from "./types";

export const DEFAULT_CENTER: [number, number] = [-122.9, 38.45];
export const DEFAULT_ZOOM = 12;
export const BASEMAP_SOURCE_ID = "ihv-basemap";
export const BASEMAP_LAYER_ID = "ihv-basemap";
export const BOUNDARY_SOURCE_ID = "ihv-boundaries";
export const SENSOR_SOURCE_ID = "ihv-sensors";
export const UGCS_LABEL_SOURCE_ID = "ihv-ugcs-labels";
export const UGCS_STIPPLE_PATTERN_IMAGE_ID = "ihv-ugcs-stipple-pattern";

/** Layers that must remain visually above catalog raster imagery. */
export const REFERENCE_LAYER_IDS = [
  "ihv-ugcs-fill",
  "ihv-ugcs-stipple",
  "ihv-ugcs-boundary-lines",
  "ihv-boundary-fill",
  "ihv-boundary-lines",
  "ihv-boundary-labels",
  "ihv-ugcs-boundary-labels",
  "ihv-sensor-points",
  "ihv-sensor-labels",
];

/** Public raster tile choices and their required attribution. */
export const BASEMAPS: Record<
  Basemap,
  { attribution: string; label: string; tiles: string[] }
> = {
  street: {
    attribution: "© OpenStreetMap contributors",
    label: "Street",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
  },
  topo: {
    attribution: "© OpenTopoMap (CC-BY-SA) · © OpenStreetMap contributors",
    label: "Topo",
    tiles: ["https://tile.opentopomap.org/{z}/{x}/{y}.png"],
  },
  satellite: {
    attribution: "Satellite tiles © Esri",
    label: "Satellite",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ],
  },
};

/** Build a MapLibre style containing only the selected basemap raster source. */
export function basemapStyle(basemap: Basemap): MapLibre.StyleSpecification {
  const definition = BASEMAPS[basemap];
  return {
    version: 8,
    sources: {
      [BASEMAP_SOURCE_ID]: {
        type: "raster",
        tiles: definition.tiles,
        tileSize: 256,
        attribution: definition.attribution,
      },
    },
    layers: [{ id: BASEMAP_LAYER_ID, type: "raster", source: BASEMAP_SOURCE_ID }],
  };
}

/** Convert map feature arrays into the GeoJSON collection shape MapLibre sources require. */
export function featureCollection(features: MapFeature[]) {
  return { type: "FeatureCollection" as const, features };
}

/** Add the sparse white stipple used to distinguish UGCS boundary fills. */
export function addUgcsStipplePattern(map: MapLibre.Map) {
  if (map.hasImage(UGCS_STIPPLE_PATTERN_IMAGE_ID)) return;
  const size = 12;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const distanceFromDot = Math.abs((x % 6) - 3) + Math.abs((y % 6) - 3);
      if (distanceFromDot > 1) continue;
      const index = (y * size + x) * 4;
      data[index] = 255;
      data[index + 1] = 255;
      data[index + 2] = 255;
      data[index + 3] = 208;
    }
  }
  map.addImage(UGCS_STIPPLE_PATTERN_IMAGE_ID, { width: size, height: size, data });
}
