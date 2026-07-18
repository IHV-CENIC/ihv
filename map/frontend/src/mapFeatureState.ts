/** Normalize feature identifiers and bounds for persisted state and MapLibre interactions. */

import type { MapFeature } from "./types";

/** Return the stable string identifier used by persisted map selections. */
export function featureStateId(feature: MapFeature): string | null {
  return feature.id == null ? null : String(feature.id);
}

/** Convert a catalog dataset ID into the safe MapLibre source and layer identifier. */
export function safeLayerId(datasetId: string | number | undefined): string {
  return `ihv-raster-${String(datasetId || "dataset").replace(/[^a-zA-Z0-9_-]/g, "-")}`;
}

/** Return valid MapLibre fit bounds when a feature supplies a four-value bounding box. */
export function featureBounds(
  feature: MapFeature,
): [[number, number], [number, number]] | null {
  if (!Array.isArray(feature.bbox) || feature.bbox.length !== 4) return null;
  const [minX, minY, maxX, maxY] = feature.bbox;
  return [
    [minX, minY],
    [maxX, maxY],
  ];
}
