/** Own MapLibre source IDs and display specifications for deliberately public Scout data. */

import type { CircleLayerSpecification, LineLayerSpecification } from "maplibre-gl";

export const SCOUT_PUBLIC_SOURCE_ID = "ihv-public-scout-events";
export const SCOUT_PUBLIC_ROUTE_SOURCE_ID = "ihv-public-scout-route";
export const SCOUT_PUBLIC_POINT_LAYER_ID = "ihv-public-scout-points";
export const SCOUT_PUBLIC_ROUTE_LAYER_ID = "ihv-public-scout-route";

/** Render public Scout points with severity colors that remain legible over imagery. */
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
