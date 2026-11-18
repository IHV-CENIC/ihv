// @ts-nocheck
/**
 * Enrich canonical vineyard-boundary features with deterministic map presentation fields.
 *
 * The catalog hook calls this owner once after loading GeoJSON. Map controls and MapLibre layers
 * then consume the resulting display names, fill treatment, and neighbor-safe colors without
 * changing the canonical boundary properties.
 */

import boundaryAliases from "../../../ingestion/config/boundary_aliases.json";

import { boundaryBounds, boundaryName } from "./mapBoundaryGeometry";

/** Canonical route-boundary names mapped to the concise labels used in the public map. */
export const BOUNDARY_DISPLAY_NAMES = Object.fromEntries(
  Object.entries({ ...boundaryAliases.routes, ...boundaryAliases.blocks }).map(
    ([canonical, alias]) => [canonical, alias.display],
  ),
);

/** Return whether a canonical feature is an explicitly typed UgCS route boundary. */
export function isUgcsRouteBoundary(feature) {
  return feature.properties?.boundary_type === "ugcs_route_boundary";
}

const BOUNDARY_COLOR_PALETTE = [
  "#d32f2f",
  "#7b1fa2",
  "#1976d2",
  "#00796b",
  "#388e3c",
  "#f57c00",
  "#5d4037",
  "#c2185b",
  "#455a64",
  "#689f38",
  "#0097a7",
  "#ef6c00",
];
const BOUNDARY_ADJACENCY_GAP = 0.00002;

/** Derive a deterministic palette offset from a canonical boundary name. */
function boundaryColorSeed(name) {
  let hash = 0;
  for (const character of name) hash = (hash * 31 + character.charCodeAt(0)) | 0;
  return Math.abs(hash);
}

/** Return the first deterministic palette color that does not appear in ``unavailable``. */
function boundaryColor(name, unavailable = new Set()) {
  const start = boundaryColorSeed(name) % BOUNDARY_COLOR_PALETTE.length;
  for (let offset = 0; offset < BOUNDARY_COLOR_PALETTE.length; offset += 1) {
    const color = BOUNDARY_COLOR_PALETTE[(start + offset) % BOUNDARY_COLOR_PALETTE.length];
    if (!unavailable.has(color)) return color;
  }
  return BOUNDARY_COLOR_PALETTE[start];
}

/** Return whether two feature bounds overlap or approach within the visual adjacency gap. */
function boundariesAreAdjacent(leftBounds, rightBounds) {
  return (
    leftBounds[0] <= rightBounds[2] + BOUNDARY_ADJACENCY_GAP &&
    leftBounds[2] + BOUNDARY_ADJACENCY_GAP >= rightBounds[0] &&
    leftBounds[1] <= rightBounds[3] + BOUNDARY_ADJACENCY_GAP &&
    leftBounds[3] + BOUNDARY_ADJACENCY_GAP >= rightBounds[1]
  );
}

/** Add map-only display properties to one canonical GeoJSON boundary feature. */
function displayBoundaryFeature(feature, displayColor = boundaryColor(boundaryName(feature))) {
  const name = boundaryName(feature);
  const isUgcs = isUgcsRouteBoundary(feature);
  return {
    ...feature,
    properties: {
      ...feature.properties,
      display_name: BOUNDARY_DISPLAY_NAMES[name] || name,
      display_color: displayColor,
      display_fill_opacity: isUgcs ? 0.1 : 0.5,
      display_is_ugcs: isUgcs,
    },
  };
}

/**
 * Add stable display fields while assigning spatial neighbors different colors when possible.
 *
 * The returned features retain canonical geometry and properties, adding only fields consumed by
 * the map presentation and UgCS-label owners.
 */
export function displayBoundaryFeatures(features) {
  const boundsByFeature = new Map(
    features.map((feature) => [feature, boundaryBounds(feature)]),
  );
  const colorsByFeature = new Map();
  const ordered = [...features].sort((left, right) => {
    const seedDifference =
      boundaryColorSeed(boundaryName(left)) - boundaryColorSeed(boundaryName(right));
    return seedDifference || boundaryName(left).localeCompare(boundaryName(right));
  });

  for (const feature of ordered) {
    const unavailable = new Set();
    for (const candidate of features) {
      const candidateColor = colorsByFeature.get(candidate);
      if (
        candidateColor &&
        boundariesAreAdjacent(boundsByFeature.get(feature), boundsByFeature.get(candidate))
      ) {
        unavailable.add(candidateColor);
      }
    }
    colorsByFeature.set(feature, boundaryColor(boundaryName(feature), unavailable));
  }

  return features.map((feature) =>
    displayBoundaryFeature(feature, colorsByFeature.get(feature)),
  );
}
