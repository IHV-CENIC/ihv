// @ts-nocheck
// Boundary-display geometry stays independent of React so the MapLibre layer can be tested
// and reused without rendering the control surface.
const BOUNDARY_DISPLAY_NAMES = {
  "Big 1/Still boundary": "Big 1",
  "Big 2/Still boundary": "Big 2",
  "Big 3/Still boundary": "Big 3",
  "Big 4/Still boundary": "Big 4",
  "C High PG boundary": "Ca",
};
const UGCS_BOUNDARY_NAMES = new Set(Object.keys(BOUNDARY_DISPLAY_NAMES));
const BIG_ONE_BOUNDARY_NAME = "Big 1/Still boundary";
const C_HIGH_BOUNDARY_NAME = "C High PG boundary";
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

function boundaryName(feature) {
  return feature.properties?.boundary_name || "Unnamed block";
}

function boundaryColorSeed(name) {
  let hash = 0;
  for (const character of name) hash = (hash * 31 + character.charCodeAt(0)) | 0;
  return Math.abs(hash);
}

function boundaryColor(name, unavailable = new Set()) {
  const start = boundaryColorSeed(name) % BOUNDARY_COLOR_PALETTE.length;
  for (let offset = 0; offset < BOUNDARY_COLOR_PALETTE.length; offset += 1) {
    const color = BOUNDARY_COLOR_PALETTE[(start + offset) % BOUNDARY_COLOR_PALETTE.length];
    if (!unavailable.has(color)) return color;
  }
  return BOUNDARY_COLOR_PALETTE[start];
}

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

function boundaryBounds(feature) {
  return coordinateBounds(feature.geometry?.coordinates);
}

function boundariesAreAdjacent(leftBounds, rightBounds) {
  return (
    leftBounds[0] <= rightBounds[2] + BOUNDARY_ADJACENCY_GAP &&
    leftBounds[2] + BOUNDARY_ADJACENCY_GAP >= rightBounds[0] &&
    leftBounds[1] <= rightBounds[3] + BOUNDARY_ADJACENCY_GAP &&
    leftBounds[3] + BOUNDARY_ADJACENCY_GAP >= rightBounds[1]
  );
}

function displayBoundaryFeature(feature, displayColor = boundaryColor(boundaryName(feature))) {
  const name = boundaryName(feature);
  return {
    ...feature,
    properties: {
      ...feature.properties,
      display_name: BOUNDARY_DISPLAY_NAMES[name] || name,
      display_color: displayColor,
      display_fill_opacity: UGCS_BOUNDARY_NAMES.has(name) ? 0.1 : 0.5,
      display_is_ugcs: UGCS_BOUNDARY_NAMES.has(name),
    },
  };
}

function displayBoundaryFeatures(features) {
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

function geometryContainsPoint(geometry, point) {
  const polygons =
    geometry?.type === "Polygon" ? [geometry.coordinates] : geometry?.coordinates || [];
  return polygons.some(
    (polygon) =>
      pointInRing(point, polygon[0]) &&
      !polygon.slice(1).some((ring) => pointInRing(point, ring)),
  );
}

function pointIsOutsideBoundaries(point, boundaries, allowedBoundaries = new Set()) {
  return boundaries.every(
    (feature) =>
      allowedBoundaries.has(feature) || !geometryContainsPoint(feature.geometry, point),
  );
}

function boundaryCenter(feature) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  return [(minX + maxX) / 2, (minY + maxY) / 2];
}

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

function outerBoundaryRings(feature) {
  const geometry = feature.geometry;
  if (geometry?.type === "Polygon") return [geometry.coordinates?.[0] || []];
  if (geometry?.type === "MultiPolygon") {
    return geometry.coordinates.map((polygon) => polygon[0] || []);
  }
  return [];
}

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

function exteriorBoundaryLabelPoint(feature, boundaries) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  const probeDistance = Math.max(Math.max(maxX - minX, maxY - minY) * 0.01, 0.000003);
  const otherUgcsBoundaries = boundaries.filter(
    (candidate) =>
      candidate !== feature && candidate.properties?.display_is_ugcs,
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

function ugcsLabelFeatures(features, allFeatures = features) {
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

export {
  BOUNDARY_DISPLAY_NAMES,
  UGCS_BOUNDARY_NAMES,
  boundaryBounds,
  boundaryName,
  displayBoundaryFeatures,
  geometryContainsPoint,
  ugcsLabelFeatures,
};
