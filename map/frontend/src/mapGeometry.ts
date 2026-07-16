// @ts-nocheck
// Boundary-display geometry stays independent of React so the MapLibre layer can be tested
// and reused without rendering the control surface.
const BOUNDARY_DISPLAY_NAMES = {
  "Big 1/Still boundary": "Big 1",
  "Big 2/Still boundary": "Big 2",
  "Big 3/Still boundary": "Big 3",
  "Big 4/Still boundary": "Big 4",
  "C High PG boundary": "Ca/Cb/Cc",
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

function pointIsWithinBounds(point, bounds) {
  return (
    point[0] >= bounds[0] &&
    point[0] <= bounds[2] &&
    point[1] >= bounds[1] &&
    point[1] <= bounds[3]
  );
}

function boundaryIntersectsBounds(feature, bounds) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  return minX <= bounds[2] && maxX >= bounds[0] && minY <= bounds[3] && maxY >= bounds[1];
}

function pointInsideBigOneOutsideOtherBoundaries(bigOne, boundaries, viewport = null) {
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
  const visibleCandidates =
    viewport && boundaryIntersectsBounds(bigOne, viewport.bounds)
      ? candidates.filter((point) => pointIsWithinBounds(point, viewport.insetBounds))
      : candidates;
  return (
    (visibleCandidates.length ? visibleCandidates : candidates).sort(
      (left, right) =>
        (left[0] - center[0]) ** 2 +
        (left[1] - center[1]) ** 2 -
        ((right[0] - center[0]) ** 2 + (right[1] - center[1]) ** 2),
    )[0] || null
  );
}

function exteriorLabelCandidates(bounds, offset) {
  const [minX, minY, maxX, maxY] = bounds;
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  return [
    { coordinates: [centerX, maxY + offset], textAnchor: "bottom" },
    { coordinates: [minX + (maxX - minX) * 0.25, maxY + offset], textAnchor: "bottom" },
    { coordinates: [minX + (maxX - minX) * 0.75, maxY + offset], textAnchor: "bottom" },
    { coordinates: [minX - offset, centerY], textAnchor: "right" },
    { coordinates: [maxX + offset, centerY], textAnchor: "left" },
    { coordinates: [centerX, minY - offset], textAnchor: "top" },
    { coordinates: [minX - offset, maxY + offset], textAnchor: "bottom-right" },
    { coordinates: [maxX + offset, maxY + offset], textAnchor: "bottom-left" },
    { coordinates: [minX - offset, minY - offset], textAnchor: "top-right" },
    { coordinates: [maxX + offset, minY - offset], textAnchor: "top-left" },
  ];
}

function exteriorTextAnchor(point, bounds) {
  const [minX, minY, maxX, maxY] = bounds;
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  if (point[1] >= maxY) return "bottom";
  if (point[1] <= minY) return "top";
  return point[0] <= centerX ? "right" : "left";
}

function nearestVisibleExteriorLabelPoint(feature, boundaries, viewport) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  const [viewportMinX, viewportMinY, viewportMaxX, viewportMaxY] = viewport.insetBounds;
  const candidates = [];
  const steps = 12;
  for (let row = 0; row < steps; row += 1) {
    for (let column = 0; column < steps; column += 1) {
      const point = [
        viewportMinX + ((column + 0.5) / steps) * (viewportMaxX - viewportMinX),
        viewportMinY + ((row + 0.5) / steps) * (viewportMaxY - viewportMinY),
      ];
      if (!pointIsOutsideBoundaries(point, boundaries)) continue;
      const distanceToBounds =
        Math.max(minX - point[0], 0, point[0] - maxX) ** 2 +
        Math.max(minY - point[1], 0, point[1] - maxY) ** 2;
      candidates.push({
        coordinates: point,
        distanceToBounds,
        textAnchor: exteriorTextAnchor(point, [minX, minY, maxX, maxY]),
      });
    }
  }
  return (
    candidates.sort((left, right) => left.distanceToBounds - right.distanceToBounds)[0] || null
  );
}

function exteriorBoundaryLabelPoint(feature, boundaries, viewport = null) {
  const [minX, minY, maxX, maxY] = boundaryBounds(feature);
  const allBounds = boundaries.reduce(
    (combined, candidate) => {
      const [candidateMinX, candidateMinY, candidateMaxX, candidateMaxY] =
        boundaryBounds(candidate);
      return [
        Math.min(combined[0], candidateMinX),
        Math.min(combined[1], candidateMinY),
        Math.max(combined[2], candidateMaxX),
        Math.max(combined[3], candidateMaxY),
      ];
    },
    [Infinity, Infinity, -Infinity, -Infinity],
  );
  const localSpan = Math.max(maxX - minX, maxY - minY);
  const globalSpan = Math.max(allBounds[2] - allBounds[0], allBounds[3] - allBounds[1]);
  const offsets = [
    viewport?.preferredOffset || localSpan * 0.015,
    localSpan * 0.03,
    localSpan * 0.08,
    globalSpan * 0.04,
    globalSpan * 0.1,
  ].map((offset) => Math.max(offset, 0.00001));
  const bounds = [minX, minY, maxX, maxY];
  const boundaryIsVisible = viewport && boundaryIntersectsBounds(feature, viewport.bounds);

  for (const offset of offsets) {
    const candidate = exteriorLabelCandidates(bounds, offset).find(({ coordinates }) => {
      if (!pointIsOutsideBoundaries(coordinates, boundaries)) return false;
      return !boundaryIsVisible || pointIsWithinBounds(coordinates, viewport.insetBounds);
    });
    if (candidate) return candidate;
  }

  if (boundaryIsVisible) {
    const candidate = nearestVisibleExteriorLabelPoint(feature, boundaries, viewport);
    if (candidate) return candidate;
  }

  const globalOffset = Math.max(globalSpan * 0.04, 0.00001);
  return {
    coordinates: [(allBounds[0] + allBounds[2]) / 2, allBounds[3] + globalOffset],
    textAnchor: "bottom",
  };
}

function ugcsLabelFeatures(features, allFeatures = features, viewport = null) {
  const bigOne = allFeatures.find(
    (feature) => boundaryName(feature) === BIG_ONE_BOUNDARY_NAME,
  );
  const caCbCcLabelPoint = pointInsideBigOneOutsideOtherBoundaries(
    bigOne,
    allFeatures,
    viewport,
  );
  return features
    .filter((feature) => feature.properties?.display_is_ugcs)
    .map((feature) => {
      const placement =
        boundaryName(feature) === C_HIGH_BOUNDARY_NAME && caCbCcLabelPoint
          ? { coordinates: caCbCcLabelPoint, textAnchor: "bottom" }
          : exteriorBoundaryLabelPoint(feature, allFeatures, viewport);
      return {
        type: "Feature",
        id: `${feature.id}-label`,
        properties: {
          display_name: feature.properties.display_name,
          display_text_anchor: placement.textAnchor,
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
  boundaryIntersectsBounds,
  boundaryName,
  displayBoundaryFeatures,
  geometryContainsPoint,
  pointIsWithinBounds,
  ugcsLabelFeatures,
};
