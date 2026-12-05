/** Own boundary and sensor MapLibre specifications that remain above catalog imagery. */

import type * as MapLibre from "maplibre-gl";
import type {
  CircleLayerSpecification,
  ExpressionSpecification,
  FillLayerSpecification,
  LayerSpecification,
  LineLayerSpecification,
  SymbolLayerSpecification,
} from "maplibre-gl";

import { SCOUT_PUBLIC_POINT_LAYER_ID, SCOUT_PUBLIC_ROUTE_LAYER_ID } from "./mapScoutLayers.ts";
import { NO_READING_COLOR } from "./sensorOverlay.ts";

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
  SCOUT_PUBLIC_ROUTE_LAYER_ID,
  SCOUT_PUBLIC_POINT_LAYER_ID,
];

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
      // An active reading overlay shades each vineyard block in its feature properties.
      "fill-color": ["coalesce", ["get", "overlay_color"], ["get", "display_color"]],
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

// The history chart marks its charted devices with a ring in each chart line color.
const CHARTED: ExpressionSpecification = ["has", "chart_color"];

/** Return the static sensor point and label layers in their required visual order. */
export function sensorLayers(): [CircleLayerSpecification, SymbolLayerSpecification] {
  return [
    {
      id: "ihv-sensor-points",
      type: "circle",
      source: SENSOR_SOURCE_ID,
      layout: {
        // Sensors can share a position, so a charted marker draws above a colored one, and a
        // colored marker draws above a gray one.
        "circle-sort-key": [
          "+",
          ["case", CHARTED, 2, 0],
          [
            "case",
            ["==", ["coalesce", ["get", "overlay_color"], NO_READING_COLOR], NO_READING_COLOR],
            0,
            1,
          ],
        ],
      },
      paint: {
        // An active reading overlay sets each marker's color in its feature properties.
        "circle-color": ["coalesce", ["get", "overlay_color"], "#f6c453"],
        "circle-opacity": 0.95,
        "circle-radius": ["case", CHARTED, 7, 5],
        "circle-stroke-color": ["coalesce", ["get", "chart_color"], "#10231f"],
        "circle-stroke-width": ["case", CHARTED, 3, 1.5],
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

/** Add the sparse white stipple used to distinguish UGCS boundary fills. */
export function addUgcsStipplePattern(map: MapLibre.Map): void {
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
