/** Shared MapLibre source, basemap, and display configuration for the public map. */

import type { FeatureCollection } from "geojson";
import type * as MapLibre from "maplibre-gl";
import type {
  CircleLayerSpecification,
  FillLayerSpecification,
  GeoJSONSourceSpecification,
  LayerSpecification,
  LineLayerSpecification,
  RasterLayerSpecification,
  RasterSourceSpecification,
  SymbolLayerSpecification,
} from "maplibre-gl";

import type { Basemap, Dataset, MapFeature } from "./types";

export const DEFAULT_CENTER: [number, number] = [-122.9, 38.45];
export const DEFAULT_ZOOM = 12;
/** Continue requesting native TiTiler imagery beyond MapLibre's default source zoom of 22. */
export const MAX_CATALOG_RASTER_ZOOM = 24;
export const BASEMAP_SOURCE_ID = "ihv-basemap";
export const BASEMAP_LAYER_ID = "ihv-basemap";
export const BOUNDARY_SOURCE_ID = "ihv-boundaries";
export const SENSOR_SOURCE_ID = "ihv-sensors";
export const UGCS_LABEL_SOURCE_ID = "ihv-ugcs-labels";
export const UGCS_STIPPLE_PATTERN_IMAGE_ID = "ihv-ugcs-stipple-pattern";
export const SCOUT_PUBLIC_SOURCE_ID = "ihv-public-scout-events";
export const SCOUT_PUBLIC_ROUTE_SOURCE_ID = "ihv-public-scout-route";
export const SCOUT_PUBLIC_POINT_LAYER_ID = "ihv-public-scout-points";
export const SCOUT_PUBLIC_ROUTE_LAYER_ID = "ihv-public-scout-route";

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
  SCOUT_PUBLIC_ROUTE_LAYER_ID,
  SCOUT_PUBLIC_POINT_LAYER_ID,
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
export function featureCollection(features: MapFeature[]): FeatureCollection {
  return { type: "FeatureCollection" as const, features };
}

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

/** Build the raster layer that renders one catalog dataset at its established opacity. */
export function catalogRasterLayer(dataset: Dataset): RasterLayerSpecification {
  return {
    id: dataset.layerId,
    type: "raster",
    source: dataset.layerId,
    paint: {
      "raster-opacity": dataset.kind === "vegetation_index" ? 0.8 : 0.72,
      "raster-fade-duration": 0,
    },
  };
}

/** Build a typed GeoJSON source for boundary, label, or sensor feature collections. */
export function mapFeatureSource(features: MapFeature[]): GeoJSONSourceSpecification {
  return { type: "geojson", data: featureCollection(features) };
}

/** Return the reference boundary layers in their required visual stack order. */
export function boundaryLayers(): LayerSpecification[] {
  const ugcsFilter: FillLayerSpecification["filter"] = [
    "==",
    ["get", "display_is_ugcs"],
    true,
  ];
  const regularBoundaryFilter: FillLayerSpecification["filter"] = [
    "==",
    ["get", "display_is_ugcs"],
    false,
  ];
  const ugcsFill: FillLayerSpecification = {
    id: "ihv-ugcs-fill",
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: ugcsFilter,
    paint: {
      "fill-color": ["get", "display_color"],
      "fill-opacity": ["get", "display_fill_opacity"],
    },
  };
  const ugcsStipple: FillLayerSpecification = {
    id: "ihv-ugcs-stipple",
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: ugcsFilter,
    paint: { "fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID, "fill-opacity": 0.9 },
  };
  const ugcsLines: LineLayerSpecification = {
    id: "ihv-ugcs-boundary-lines",
    type: "line",
    source: BOUNDARY_SOURCE_ID,
    filter: ugcsFilter,
    paint: {
      "line-color": ["get", "display_color"],
      "line-opacity": 0.9,
      "line-width": 1.5,
    },
  };
  const regularFill: FillLayerSpecification = {
    id: "ihv-boundary-fill",
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: regularBoundaryFilter,
    paint: {
      "fill-color": ["get", "display_color"],
      "fill-opacity": ["get", "display_fill_opacity"],
    },
  };
  const regularLines: LineLayerSpecification = {
    id: "ihv-boundary-lines",
    type: "line",
    source: BOUNDARY_SOURCE_ID,
    filter: regularBoundaryFilter,
    paint: {
      "line-color": ["get", "display_color"],
      "line-opacity": 0.9,
      "line-width": 1.5,
    },
  };
  const regularLabels: SymbolLayerSpecification = {
    id: "ihv-boundary-labels",
    type: "symbol",
    source: BOUNDARY_SOURCE_ID,
    filter: regularBoundaryFilter,
    layout: {
      "text-field": ["get", "display_name"],
      "text-size": 11,
      "text-allow-overlap": false,
    },
    paint: { "text-color": "#eef6ef", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
  };
  const ugcsLabels: SymbolLayerSpecification = {
    id: "ihv-ugcs-boundary-labels",
    type: "symbol",
    source: UGCS_LABEL_SOURCE_ID,
    layout: {
      "text-field": ["get", "display_name"],
      "text-font": ["Open Sans Italic", "Arial Unicode MS Regular"],
      "text-size": 12,
      "text-anchor": ["get", "display_text_anchor"],
      "text-offset": ["get", "display_text_offset"],
      "text-allow-overlap": true,
    },
    paint: { "text-color": "#f7f0ff", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
  };
  return [
    ugcsFill,
    ugcsStipple,
    ugcsLines,
    regularFill,
    regularLines,
    regularLabels,
    ugcsLabels,
  ];
}

/** Return the static sensor point and label layers in their required visual order. */
export function sensorLayers(): [CircleLayerSpecification, SymbolLayerSpecification] {
  return [
    {
      id: "ihv-sensor-points",
      type: "circle",
      source: SENSOR_SOURCE_ID,
      paint: {
        "circle-color": "#f6c453",
        "circle-opacity": 0.95,
        "circle-radius": 5,
        "circle-stroke-color": "#10231f",
        "circle-stroke-width": 1.5,
      },
    },
    {
      id: "ihv-sensor-labels",
      type: "symbol",
      source: SENSOR_SOURCE_ID,
      layout: {
        "text-field": ["get", "label"],
        "text-size": 11,
        "text-offset": [0, 1.1],
        "text-anchor": "top",
        "text-allow-overlap": false,
      },
      paint: {
        "text-color": "#fff4c9",
        "text-halo-color": "#10231f",
        "text-halo-width": 1.5,
      },
    },
  ];
}

/** Render public scout points with severity colors that remain legible over imagery. */
export function scoutPublicPointLayer(): CircleLayerSpecification {
  return {
    id: SCOUT_PUBLIC_POINT_LAYER_ID,
    type: "circle",
    source: SCOUT_PUBLIC_SOURCE_ID,
    paint: {
      "circle-color": [
        "match",
        ["get", "severity"],
        "critical",
        "#df6464",
        "high",
        "#f2a65a",
        "medium",
        "#f6c453",
        "low",
        "#79b9d6",
        "#a8d9b2",
      ],
      "circle-opacity": 0.94,
      "circle-radius": 7,
      "circle-stroke-color": "#10231f",
      "circle-stroke-width": 2,
    },
  };
}

/** Render the selected public event's bounded route context above raster imagery. */
export function scoutPublicRouteLayer(): LineLayerSpecification {
  return {
    id: SCOUT_PUBLIC_ROUTE_LAYER_ID,
    type: "line",
    source: SCOUT_PUBLIC_ROUTE_SOURCE_ID,
    paint: {
      "line-color": "#a8d9b2",
      "line-opacity": 0.9,
      "line-width": 3,
    },
  };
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
