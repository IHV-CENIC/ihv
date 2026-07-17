// @ts-nocheck
/**
 * Provide pure coordinate and polygon predicates for the static vineyard boundaries.
 *
 * Boundary presentation and UgCS label placement both depend on these functions, but neither
 * needs to own how a polygon is measured or queried. Keeping this module React- and
 * MapLibre-independent makes those spatial contracts reusable in the catalog and layer hooks.
 */

/** Return the canonical boundary name, including a stable fallback for malformed features. */
export function boundaryName(feature) {
  return feature.properties?.boundary_name || "Unnamed block";
}

/** Walk nested GeoJSON coordinates and extend ``bounds`` in place. */
function coordinateBounds(coordinates, bounds = [Infinity, Infinity, -Infinity, -Infinity]) {
  if (!Array.isArray(coordinates)) return bounds;
  if (typeof coordinates[0] === "number" && typeof coordinates[1] === "number") {
    bounds[0] = Math.min(bounds[0], coordinates[0]);
    bounds[1] = Math.min(bounds[1], coordinates[1]);
    bounds[2] = Math.max(bounds[2], coordinates[0]);
    bounds[3] = Math.max(bounds[3], coordinates[1]);
    return bounds;
  }
  for (const child of coordinates) coordinateBounds(child, bounds);
  return bounds;
}

/** Return the ``[minX, minY, maxX, maxY]`` bounds for a boundary feature. */
export function boundaryBounds(feature) {
  return coordinateBounds(feature.geometry?.coordinates);
}

/** Return whether a point falls within one closed linear ring. */
function pointInRing(point, ring) {
  let inside = false;
  for (
    let current = 0, previous = ring.length - 1;
    current < ring.length;
    previous = current++
  ) {
    const [currentX, currentY] = ring[current];
    const [previousX, previousY] = ring[previous];
    const crosses =
      currentY > point[1] !== previousY > point[1] &&
      point[0] <
        ((previousX - currentX) * (point[1] - currentY)) / (previousY - currentY) + currentX;
    if (crosses) inside = !inside;
  }
  return inside;
}

/**
 * Return whether a point lies inside a Polygon or MultiPolygon, excluding interior holes.
 *
 * Unsupported or incomplete GeoJSON safely behaves as an empty geometry so a malformed feature
 * cannot suppress a valid UgCS label candidate.
 */
export function geometryContainsPoint(geometry, point) {
  const polygons =
    geometry?.type === "Polygon" ? [geometry.coordinates] : geometry?.coordinates || [];
  return polygons.some(
    (polygon) =>
      pointInRing(point, polygon[0]) &&
      !polygon.slice(1).some((ring) => pointInRing(point, ring)),
  );
}
