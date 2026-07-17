// @ts-nocheck
/**
 * Build stable, feature-owned MapLibre label features for the UgCS route boundaries.
 *
 * This module consumes the display fields added by ``mapBoundaryPresentation`` and the pure
 * polygon predicates from ``mapBoundaryGeometry``. It deliberately returns GeoJSON features
 * rather than manipulating a MapLibre layer so layer synchronization stays a separate concern.
 */

import {
  boundaryBounds,
  boundaryName,
  geometryContainsPoint,
} from "./mapBoundaryGeometry";

const BIG_ONE_BOUNDARY_NAME = "Big 1/Still boundary";
const C_HIGH_BOUNDARY_NAME = "C High PG boundary";

/** Return whether a candidate point is outside every boundary except allowed features. */
function pointIsOutsideBoundaries(point, boundaries, allowedBoundaries = new Set()) {
  return boundaries.every(
    (feature) =>
      allowedBoundaries.has(feature) || !geometryContainsPoint(feature.geometry, point),
  );
}

/** Return the center of a feature's coordinate bounds for distance comparisons. */
function boundaryCenter(feature) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  return [(minX + maxX) / 2, (minY + maxY) / 2];
}

/**
 * Find a stable point within Big 1 while excluding every overlapping boundary.
 *
 * A fixed grid gives the Ca label a predictable free-space candidate without depending on the
 * current viewport or map zoom.
 */
function pointInsideBigOneOutsideOtherBoundaries(bigOne, boundaries) {
  if (!bigOne) return null;
  const [minX, minY, maxX, maxY] = boundaryBounds(bigOne);
  const center = [(minX + maxX) / 2, (minY + maxY) / 2];
  const candidates = [];
  const steps = 24;
  for (let row = 0; row < steps; row += 1) {
    for (let column = 0; column < steps; column += 1) {
      const point = [
        minX + ((column + 0.5) / steps) * (maxX - minX),
        minY + ((row + 0.5) / steps) * (maxY - minY),
      ];
      if (!geometryContainsPoint(bigOne.geometry, point)) continue;
      if (!pointIsOutsideBoundaries(point, boundaries, new Set([bigOne]))) continue;
      candidates.push(point);
    }
  }
  return (
    candidates.sort(
      (left, right) =>
        (left[0] - center[0]) ** 2 +
        (left[1] - center[1]) ** 2 -
        ((right[0] - center[0]) ** 2 + (right[1] - center[1]) ** 2),
    )[0] || null
  );
}

/** Return exterior rings from Polygon and MultiPolygon boundary features. */
function outerBoundaryRings(feature) {
  const geometry = feature.geometry;
  if (geometry?.type === "Polygon") return [geometry.coordinates?.[0] || []];
  if (geometry?.type === "MultiPolygon") {
    return geometry.coordinates.map((polygon) => polygon[0] || []);
  }
  return [];
}

/** Choose the MapLibre text anchor and fixed offset that point away from an edge normal. */
function labelTextPlacement(normal) {
  if (Math.abs(normal[0]) > Math.abs(normal[1])) {
    return normal[0] > 0
      ? { textAnchor: "left", textOffset: [0.45, 0] }
      : { textAnchor: "right", textOffset: [-0.45, 0] };
  }
  return normal[1] > 0
    ? { textAnchor: "bottom", textOffset: [0, -0.45] }
    : { textAnchor: "top", textOffset: [0, 0.45] };
}

/**
 * Choose the clearest stable exterior edge point for one Big route boundary label.
 *
 * Candidate points remain on the owning feature's outer ring, while the text offset carries the
 * label just outside that edge. The ranking prefers clearance from other UgCS boundaries.
 */
function exteriorBoundaryLabelPoint(feature, boundaries) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  const probeDistance = Math.max(Math.max(maxX - minX, maxY - minY) * 0.01, 0.000003);
  const otherUgcsBoundaries = boundaries.filter(
    (candidate) => candidate !== feature && candidate.properties?.display_is_ugcs,
  );
  const candidates = [];

  for (const ring of outerBoundaryRings(feature)) {
    for (let index = 1; index < ring.length; index += 1) {
      const previous = ring[index - 1];
      const current = ring[index];
      const deltaX = current[0] - previous[0];
      const deltaY = current[1] - previous[1];
      const length = Math.hypot(deltaX, deltaY);
      if (!length) continue;
      const coordinates = [(previous[0] + current[0]) / 2, (previous[1] + current[1]) / 2];
      for (const normal of [
        [-deltaY / length, deltaX / length],
        [deltaY / length, -deltaX / length],
      ]) {
        const probe = [
          coordinates[0] + normal[0] * probeDistance,
          coordinates[1] + normal[1] * probeDistance,
        ];
        if (geometryContainsPoint(feature.geometry, probe)) continue;
        const nearestOtherCenterDistance = otherUgcsBoundaries.length
          ? Math.min(
              ...otherUgcsBoundaries.map((candidate) => {
                const center = boundaryCenter(candidate);
                return (coordinates[0] - center[0]) ** 2 + (coordinates[1] - center[1]) ** 2;
              }),
            )
          : Infinity;
        candidates.push({
          ...labelTextPlacement(normal),
          clearOfOtherUgcs: otherUgcsBoundaries.every(
            (candidate) => !geometryContainsPoint(candidate.geometry, probe),
          ),
          coordinates,
          nearestOtherCenterDistance,
          segmentLength: length,
        });
      }
    }
  }

  const placement = candidates.sort(
    (left, right) =>
      Number(right.clearOfOtherUgcs) - Number(left.clearOfOtherUgcs) ||
      right.nearestOtherCenterDistance - left.nearestOtherCenterDistance ||
      right.segmentLength - left.segmentLength ||
      left.coordinates[0] - right.coordinates[0] ||
      left.coordinates[1] - right.coordinates[1],
  )[0];
  if (placement) return placement;

  return {
    coordinates: [(minX + maxX) / 2, maxY],
    textAnchor: "bottom",
    textOffset: [0, -0.45],
  };
}

/**
 * Produce display-ready point features for visible UgCS route-boundary labels.
 *
 * Big 1–4 labels stay attached to their respective exterior edges. The ``Ca`` label uses the
 * stable interior free-space point in Big 1 when that point can be found.
 */
export function ugcsLabelFeatures(features, allFeatures = features) {
  const bigOne = allFeatures.find(
    (feature) => boundaryName(feature) === BIG_ONE_BOUNDARY_NAME,
  );
  const caCbCcLabelPoint = pointInsideBigOneOutsideOtherBoundaries(bigOne, allFeatures);
  return features
    .filter((feature) => feature.properties?.display_is_ugcs)
    .map((feature) => {
      const placement =
        boundaryName(feature) === C_HIGH_BOUNDARY_NAME && caCbCcLabelPoint
          ? { coordinates: caCbCcLabelPoint, textAnchor: "bottom" }
          : exteriorBoundaryLabelPoint(feature, allFeatures);
      return {
        type: "Feature",
        id: `${feature.id}-label`,
        properties: {
          display_name: feature.properties.display_name,
          display_text_anchor: placement.textAnchor,
          display_text_offset: placement.textOffset || [0, 0],
        },
        geometry: {
          type: "Point",
          coordinates: placement.coordinates,
        },
      };
    });
}
