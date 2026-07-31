/** Own public-map viewport defaults, raster basemap choices, and base-style construction. */

import type * as MapLibre from "maplibre-gl";

import type { Basemap } from "./types";

export const DEFAULT_CENTER: [number, number] = [-122.9, 38.45];
export const DEFAULT_ZOOM = 12;
export const BASEMAP_SOURCE_ID = "ihv-basemap";
export const BASEMAP_LAYER_ID = "ihv-basemap";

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
