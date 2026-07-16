/* global maplibregl */

const STAC_SEARCH_URL = "/stac/search";
const TITILER_URL = "/titiler";
const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";
const SENSOR_GEOJSON_URL = "/sensors.geojson";
const BOUNDARY_SOURCE_ID = "ihv-boundaries";
const SENSOR_SOURCE_ID = "ihv-sensors";
const BOUNDARY_FILL_LAYER_ID = "ihv-boundary-fill";
const BOUNDARY_LINE_LAYER_ID = "ihv-boundary-lines";
const BOUNDARY_LABEL_LAYER_ID = "ihv-boundary-labels";
const UGCS_FILL_LAYER_ID = "ihv-ugcs-fill";
const UGCS_STIPPLE_LAYER_ID = "ihv-ugcs-stipple";
const UGCS_BOUNDARY_LINE_LAYER_ID = "ihv-ugcs-boundary-lines";
const UGCS_LABEL_SOURCE_ID = "ihv-ugcs-labels";
const UGCS_BOUNDARY_LABEL_LAYER_ID = "ihv-ugcs-boundary-labels";
const UGCS_STIPPLE_PATTERN_IMAGE_ID = "ihv-ugcs-stipple-pattern";
const SENSOR_CIRCLE_LAYER_ID = "ihv-sensor-points";
const SENSOR_LABEL_LAYER_ID = "ihv-sensor-labels";
const DEFAULT_CENTER = [-122.9, 38.45];
const DEFAULT_ZOOM = 12;
const UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v1";
const UI_STATE_VERSION = 1;
const SENSOR_LABEL_MAX_SCALE_METERS = 100;
const SENSOR_LABEL_REFERENCE_PIXELS = 100;
const EARTH_CIRCUMFERENCE_METERS = 40075016.68557849;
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
const DATASET_BLOCK_DISPLAY_NAMES = {
  Ca: "Ca/Cb/Cc",
  "C High PG": "Ca/Cb/Cc",
  "C High PG boundary": "Ca/Cb/Cc",
};
const DATASET_SOURCE_DISPLAY_NAMES = {
  dji: "DJI",
  gis: "GIS",
  i360: "I360",
  m3m: "M3M",
};

const state = {
  boundaries: [],
  boundaryLabelUpdateQueued: false,
  datasets: [],
  draggedDatasetLayerId: null,
  loaded: {
    boundaries: false,
    datasets: false,
    sensors: false,
  },
  map: null,
  persistedUiState: loadPersistedUiState(),
  selectedDate: null,
  sensors: [],
};

const DATASET_LABELS = {
  rgb: "RGB",
  multispectral: "Multispectral",
  ndvi: "Vegetation indices",
};

function featureStateId(feature) {
  return feature?.id == null ? null : String(feature.id);
}

function selectedFeatureIds(items) {
  return items
    .filter(({ enabled }) => enabled)
    .map(({ feature }) => featureStateId(feature))
    .filter(Boolean);
}

function savedFeatureIds(key) {
  const ids = state.persistedUiState[key];
  return Array.isArray(ids) ? new Set(ids.map(String)) : null;
}

function restoreEnabledFeatures(items, key) {
  const selectedIds = savedFeatureIds(key);
  if (!selectedIds) return;
  for (const item of items) item.enabled = selectedIds.has(featureStateId(item.feature));
}

function restoreFeatureOrder(items, key) {
  const ids = state.persistedUiState[key];
  if (!Array.isArray(ids)) return;
  const positions = new Map(ids.map((id, index) => [String(id), index]));
  items.sort((left, right) => {
    const leftPosition = positions.get(featureStateId(left.feature));
    const rightPosition = positions.get(featureStateId(right.feature));
    if (leftPosition === undefined && rightPosition === undefined) return 0;
    if (leftPosition === undefined) return 1;
    if (rightPosition === undefined) return -1;
    return leftPosition - rightPosition;
  });
}

function loadPersistedUiState() {
  try {
    const serialized = window.localStorage?.getItem(UI_STATE_STORAGE_KEY);
    if (!serialized) return {};
    const saved = JSON.parse(serialized);
    return saved?.version === UI_STATE_VERSION && typeof saved === "object" ? saved : {};
  } catch {
    return {};
  }
}

function savedViewport() {
  const viewport = state.persistedUiState.viewport;
  if (!viewport || !Array.isArray(viewport.center) || viewport.center.length !== 2)
    return null;
  const center = viewport.center.map(Number);
  const zoom = Number(viewport.zoom);
  return center.every(Number.isFinite) && Number.isFinite(zoom) ? { center, zoom } : null;
}

function restoreDisclosureState(root = document) {
  const disclosures = state.persistedUiState.disclosures;
  for (const details of root.querySelectorAll("details[data-ui-state-key]")) {
    const key = details.dataset.uiStateKey;
    if (typeof disclosures?.[key] === "boolean") details.open = disclosures[key];
    if (details.dataset.uiStateBound === "true") continue;
    details.dataset.uiStateBound = "true";
    details.addEventListener("toggle", persistUiState);
  }
}

function disclosureStates() {
  return Object.fromEntries(
    [...document.querySelectorAll("details[data-ui-state-key]")].map((details) => [
      details.dataset.uiStateKey,
      details.open,
    ]),
  );
}

function persistedSensorVisibility() {
  const toggle = document.querySelector("#sensors-toggle");
  return toggle ? toggle.checked : true;
}

function currentViewport() {
  if (!state.map?.getCenter || !state.map?.getZoom) return undefined;
  const center = state.map.getCenter();
  const zoom = state.map.getZoom();
  if (!Number.isFinite(center.lng) || !Number.isFinite(center.lat) || !Number.isFinite(zoom)) {
    return undefined;
  }
  return { center: [center.lng, center.lat], zoom };
}

function persistUiState() {
  try {
    const persisted = {
      ...state.persistedUiState,
      disclosures: disclosureStates(),
      version: UI_STATE_VERSION,
    };
    const viewport = currentViewport();
    if (viewport) persisted.viewport = viewport;
    if (state.loaded.datasets) {
      persisted.enabledDatasetIds = selectedFeatureIds(state.datasets);
      persisted.orderedDatasetIds = state.datasets.map(({ feature }) =>
        featureStateId(feature),
      );
      persisted.selectedDate = state.selectedDate;
    }
    if (state.loaded.boundaries) {
      persisted.enabledBoundaryIds = selectedFeatureIds(state.boundaries);
    }
    if (state.loaded.sensors) {
      persisted.enabledSensorIds = selectedFeatureIds(state.sensors);
      persisted.sensorsVisible = persistedSensorVisibility();
    }
    window.localStorage?.setItem(UI_STATE_STORAGE_KEY, JSON.stringify(persisted));
    state.persistedUiState = persisted;
  } catch {
    // Private browsing and restrictive browser policies can disable local storage.
  }
}

function setStatus(message, status = "ready") {
  const element = document.querySelector("#status");
  element.textContent = message;
  element.dataset.state = status;
}

function safeLayerId(datasetId) {
  return `ihv-raster-${String(datasetId || "dataset").replace(/[^a-zA-Z0-9_-]/g, "-")}`;
}

function datasetKind(feature) {
  const values = [
    feature.id,
    feature.properties?.["ihv:modality"],
    feature.properties?.modality,
    feature.properties?.title,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  if (values.includes("ndvi") || values.includes("vegetation")) return "ndvi";
  if (values.includes("multispectral")) return "multispectral";
  return "rgb";
}

function assetIsRaster(asset) {
  const href = typeof asset?.href === "string" ? asset.href : "";
  const mediaType = typeof asset?.type === "string" ? asset.type : "";
  return (
    /^https?:\/\//i.test(href) &&
    (mediaType.includes("tiff") || /\.tif{1,2}(?:$|\?)/i.test(href))
  );
}

function findRasterAsset(feature) {
  return Object.values(feature.assets || {}).find(assetIsRaster) || null;
}

function formatDate(feature) {
  return datasetDate(feature) || "Date unknown";
}

function datasetDate(feature) {
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return null;
  const date = new Date(datetime);
  return Number.isNaN(date.valueOf()) ? null : date.toISOString().slice(0, 10);
}

function formatDatasetName(feature) {
  return [
    datasetGenerationSource(feature),
    datasetFormat(feature),
    datasetBlock(feature),
  ].join(" - ");
}

function datasetMetadataText(feature) {
  const properties = feature.properties || {};
  return [
    feature.id,
    properties["ihv:source"],
    properties["ihv:modality"],
    properties["ihv:processing_metadata"],
    properties["ihv:public_asset_uri"],
    properties["ihv:source_set_id"],
  ]
    .filter(Boolean)
    .map((value) => (typeof value === "string" ? value : JSON.stringify(value)))
    .join(" ")
    .toLowerCase();
}

function datasetGenerationSource(feature) {
  const metadata = datasetMetadataText(feature);
  if (metadata.includes("pix4d")) return "Pix4D";
  if (
    metadata.includes("opendronemap") ||
    metadata.includes("scaleodm") ||
    metadata.includes("odm")
  ) {
    return "ODM";
  }
  const source = String(feature.properties?.["ihv:source"] || "").trim();
  if (!source) return "Unknown";
  return DATASET_SOURCE_DISPLAY_NAMES[source.toLowerCase()] || source;
}

function datasetFormat(feature) {
  const metadata = datasetMetadataText(feature);
  if (metadata.includes("ndvi")) return "NDVI";
  if (metadata.includes("ndre")) return "NDRE";
  if (metadata.includes("orthomosaic") || metadata.includes("orthophoto")) {
    return "Orthomosaic";
  }
  if (metadata.includes("multispectral")) return "Multispectral";
  if (metadata.includes("rgb")) return "RGB";
  return "Raster";
}

function datasetBlock(feature) {
  const block = String(feature.properties?.["ihv:block_id"] || "").trim();
  if (!block) return "All";
  return DATASET_BLOCK_DISPLAY_NAMES[block] || BOUNDARY_DISPLAY_NAMES[block] || block;
}

function assetLooksRgbProduct(asset) {
  return /(?:\.rgb\.|rgb)/i.test(asset.href);
}

function usesVegetationScale(asset, kind) {
  return (kind === "multispectral" || kind === "ndvi") && !assetLooksRgbProduct(asset);
}

function tileUrl(asset, kind) {
  const params = new URLSearchParams({ url: asset.href });
  if (kind === "multispectral" && usesVegetationScale(asset, kind)) {
    params.set("expression", "(b3-b1)/(b3+b1)");
    params.set("nodata", "0");
    params.set("rescale", "-1,1");
    params.set("colormap_name", "rdylgn");
  }
  if (kind === "ndvi" && usesVegetationScale(asset, kind)) {
    params.set("nodata", "0");
    params.set("rescale", "-1,1");
    params.set("colormap_name", "rdylgn");
  }
  return `${TITILER_URL}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?${params}`;
}

function featureBounds(feature) {
  if (!Array.isArray(feature.bbox) || feature.bbox.length !== 4) return null;
  const [minX, minY, maxX, maxY] = feature.bbox;
  return [
    [minX, minY],
    [maxX, maxY],
  ];
}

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

function fitMapToBounds(bounds) {
  if (!Array.isArray(bounds) || bounds.length !== 4) return;
  const [minX, minY, maxX, maxY] = bounds;
  state.map.fitBounds(
    [
      [minX, minY],
      [maxX, maxY],
    ],
    { padding: 48, maxZoom: 15, duration: 0 },
  );
}

function addDatasetToMap(dataset) {
  const sourceId = dataset.layerId;
  const sourceBounds =
    Array.isArray(dataset.feature.bbox) && dataset.feature.bbox.length === 4
      ? { bounds: dataset.feature.bbox }
      : {};
  state.map.addSource(sourceId, {
    type: "raster",
    tiles: [dataset.tileUrl],
    tileSize: 256,
    attribution: "IHV imagery · TiTiler",
    ...sourceBounds,
  });
  state.map.addLayer({
    id: sourceId,
    type: "raster",
    source: sourceId,
    paint: {
      "raster-opacity": dataset.kind === "ndvi" ? 0.8 : 0.72,
      "raster-fade-duration": 0,
    },
    layout: { visibility: "visible" },
  });
}

function addUgcsStipplePattern() {
  if (state.map.hasImage(UGCS_STIPPLE_PATTERN_IMAGE_ID)) return;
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
  state.map.addImage(UGCS_STIPPLE_PATTERN_IMAGE_ID, { width: size, height: size, data });
}

function datasetIsVisible(dataset) {
  return dataset.enabled && (!state.selectedDate || dataset.date === state.selectedDate);
}

function updateVegetationScaleLegend() {
  const legend = document.querySelector("#vegetation-scale-legend");
  if (!legend) return;
  legend.hidden = !state.datasets.some(
    (dataset) => datasetIsVisible(dataset) && dataset.usesVegetationScale,
  );
}

function createVegetationScaleLegendControl() {
  const container = document.createElement("aside");
  container.id = "vegetation-scale-legend";
  container.className = "maplibregl-ctrl map-scale-legend";
  container.hidden = true;
  container.setAttribute("aria-label", "Vegetation index color scale");

  const title = document.createElement("strong");
  title.className = "map-scale-legend-title";
  title.textContent = "Vegetation index";
  const ramp = document.createElement("div");
  ramp.className = "map-scale-legend-ramp";
  ramp.setAttribute("aria-hidden", "true");
  const labels = document.createElement("div");
  labels.className = "map-scale-legend-labels";
  for (const label of ["Low −1", "0", "High +1"]) {
    const item = document.createElement("span");
    item.textContent = label;
    labels.append(item);
  }
  container.append(title, ramp, labels);

  return {
    onAdd() {
      return container;
    },
    onRemove() {
      container.remove();
    },
  };
}

function updateDatasetVisibility() {
  for (const dataset of state.datasets) {
    const visible = datasetIsVisible(dataset);
    state.map.setLayoutProperty(dataset.layerId, "visibility", visible ? "visible" : "none");
  }
  updateDatasetCount();
  updateVegetationScaleLegend();
}

function updateDatasetCount() {
  const count = document.querySelector("#dataset-count");
  if (!count) return;
  const selected = state.datasets.filter(({ enabled }) => enabled).length;
  count.textContent = `${selected}/${state.datasets.length}`;
}

function syncDatasetCheckboxes() {
  const selectedLayerIds = new Set(
    state.datasets.filter(({ enabled }) => enabled).map(({ layerId }) => layerId),
  );
  for (const checkbox of document.querySelectorAll("#dataset-list input")) {
    checkbox.checked = selectedLayerIds.has(checkbox.dataset.datasetId);
  }
}

function setAllDatasets(enabled) {
  for (const dataset of state.datasets) dataset.enabled = enabled;
  syncDatasetCheckboxes();
  updateDatasetVisibility();
  persistUiState();
}

function bindDatasetSelectionActions() {
  document.querySelector("#imagery-all").onclick = () => setAllDatasets(true);
  document.querySelector("#imagery-none").onclick = () => setAllDatasets(false);
  document.querySelector("#imagery-invert").onclick = () => {
    for (const dataset of state.datasets) dataset.enabled = !dataset.enabled;
    syncDatasetCheckboxes();
    updateDatasetVisibility();
    persistUiState();
  };
}

function firstReferenceLayerId() {
  const referenceLayerIds = [
    UGCS_FILL_LAYER_ID,
    UGCS_STIPPLE_LAYER_ID,
    UGCS_BOUNDARY_LINE_LAYER_ID,
    BOUNDARY_FILL_LAYER_ID,
    BOUNDARY_LINE_LAYER_ID,
    BOUNDARY_LABEL_LAYER_ID,
    UGCS_BOUNDARY_LABEL_LAYER_ID,
    SENSOR_CIRCLE_LAYER_ID,
    SENSOR_LABEL_LAYER_ID,
  ];
  return referenceLayerIds.find((layerId) => state.map.getLayer(layerId));
}

function updateDatasetRenderOrder() {
  if (!state.map?.moveLayer) return;
  const beforeLayerId = firstReferenceLayerId();
  for (const dataset of [...state.datasets].reverse()) {
    if (!state.map.getLayer(dataset.layerId)) continue;
    if (beforeLayerId) {
      state.map.moveLayer(dataset.layerId, beforeLayerId);
    } else {
      state.map.moveLayer(dataset.layerId);
    }
  }
}

function reorderedDatasetItems(datasets, draggedLayerId, targetLayerId, placeAfter) {
  const ordered = [...datasets];
  const draggedIndex = ordered.findIndex(({ layerId }) => layerId === draggedLayerId);
  const targetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  if (draggedIndex < 0 || targetIndex < 0 || draggedIndex === targetIndex) return null;
  const [draggedDataset] = ordered.splice(draggedIndex, 1);
  const currentTargetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  ordered.splice(currentTargetIndex + (placeAfter ? 1 : 0), 0, draggedDataset);
  return ordered;
}

function reorderDataset(draggedLayerId, targetLayerId, placeAfter) {
  const reordered = reorderedDatasetItems(
    state.datasets,
    draggedLayerId,
    targetLayerId,
    placeAfter,
  );
  if (!reordered) return;
  state.datasets = reordered;
  renderDatasetList();
  updateDatasetRenderOrder();
  persistUiState();
}

function clearDatasetDropTargets() {
  for (const card of document.querySelectorAll(".dataset-order-card.is-drop-target")) {
    card.classList.remove("is-drop-target");
  }
}

function appendDatasetOrderCard(container, dataset) {
  const card = document.createElement("div");
  card.className = "dataset-order-card";
  card.draggable = true;
  card.dataset.datasetId = dataset.layerId;
  card.setAttribute(
    "aria-label",
    `Drag ${formatDatasetName(dataset.feature)} to change imagery draw order`,
  );

  const handle = document.createElement("span");
  handle.className = "dataset-order-handle";
  handle.setAttribute("aria-hidden", "true");
  handle.textContent = "⠿";
  const content = document.createElement("span");
  content.className = "dataset-order-content";
  const name = document.createElement("span");
  name.className = "dataset-name";
  name.textContent = formatDatasetName(dataset.feature);
  const meta = document.createElement("span");
  meta.className = "dataset-meta";
  meta.textContent = `${dataset.kind.toUpperCase()} · ${formatDate(dataset.feature)}`;
  content.append(name, meta);
  card.append(handle, content);

  card.addEventListener("dragstart", (event) => {
    state.draggedDatasetLayerId = dataset.layerId;
    card.classList.add("is-dragging");
    event.dataTransfer?.setData("text/plain", dataset.layerId);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
  });
  card.addEventListener("dragover", (event) => {
    event.preventDefault();
    card.classList.add("is-drop-target");
    if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
  });
  card.addEventListener("dragleave", () => card.classList.remove("is-drop-target"));
  card.addEventListener("drop", (event) => {
    event.preventDefault();
    const draggedLayerId =
      state.draggedDatasetLayerId || event.dataTransfer?.getData("text/plain");
    const bounds = card.getBoundingClientRect();
    clearDatasetDropTargets();
    reorderDataset(
      draggedLayerId,
      dataset.layerId,
      event.clientY > bounds.top + bounds.height / 2,
    );
  });
  card.addEventListener("dragend", () => {
    state.draggedDatasetLayerId = null;
    card.classList.remove("is-dragging");
    clearDatasetDropTargets();
  });
  container.append(card);
}

function renderDatasetDrawOrder(list) {
  const stack = document.createElement("section");
  stack.className = "dataset-draw-order";
  const heading = document.createElement("p");
  heading.className = "dataset-draw-order-heading";
  heading.textContent = "Layer stack · top renders on top";
  const cards = document.createElement("div");
  cards.className = "dataset-order-list";
  for (const dataset of state.datasets) appendDatasetOrderCard(cards, dataset);
  stack.append(heading, cards);
  list.append(stack);
}

function renderDatasetList() {
  const list = document.querySelector("#dataset-list");
  const empty = document.querySelector("#empty-state");
  list.replaceChildren();
  empty.hidden = state.datasets.length > 0;
  if (state.datasets.length) renderDatasetDrawOrder(list);

  for (const kind of ["rgb", "multispectral", "ndvi"]) {
    const datasets = state.datasets.filter((dataset) => dataset.kind === kind);
    if (!datasets.length) continue;
    const group = document.createElement("details");
    group.className = "layer-group";
    group.dataset.uiStateKey = `dataset-kind:${kind}`;
    group.open = true;
    const summary = document.createElement("summary");
    const title = document.createElement("span");
    title.textContent = DATASET_LABELS[kind];
    const groupCount = document.createElement("span");
    groupCount.className = "group-count";
    groupCount.textContent = String(datasets.length);
    summary.append(title, groupCount);
    const controls = document.createElement("div");
    controls.className = "dataset-list";
    group.append(summary, controls);

    for (const dataset of datasets) {
      const card = document.createElement("div");
      card.className = "dataset-card";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.id = dataset.layerId;
      checkbox.checked = dataset.enabled;
      checkbox.dataset.datasetId = dataset.layerId;
      checkbox.addEventListener("change", () => {
        dataset.enabled = checkbox.checked;
        updateDatasetVisibility();
        persistUiState();
      });

      const label = document.createElement("label");
      label.htmlFor = dataset.layerId;
      const name = document.createElement("span");
      name.className = "dataset-name";
      name.textContent = formatDatasetName(dataset.feature);
      const meta = document.createElement("span");
      meta.className = "dataset-meta";
      meta.textContent = `${dataset.kind.toUpperCase()} · ${formatDate(dataset.feature)}`;
      label.append(name, meta);
      card.append(checkbox, label);
      controls.append(card);
    }
    list.append(group);
  }
  restoreDisclosureState(list);
}

function renderTimeline() {
  const dates = [...new Set(state.datasets.map(({ date }) => date).filter(Boolean))].sort();
  const timeline = document.querySelector("#timeline");
  if (!dates.length) return;
  timeline.hidden = false;
  const slider = document.querySelector("#timeline-slider");
  slider.max = String(dates.length - 1);
  const restoredDate = state.persistedUiState.selectedDate;
  const selectedDate = dates.includes(restoredDate) ? restoredDate : null;
  slider.value = String(selectedDate ? dates.indexOf(selectedDate) : dates.length - 1);
  const dateTrack = document.querySelector("#timeline-dates");
  dateTrack.replaceChildren();
  for (const date of dates) {
    const marker = document.createElement("span");
    marker.title = date;
    marker.setAttribute("aria-label", `Imagery available ${date}`);
    dateTrack.append(marker);
  }
  const selectDate = (date, persist = false) => {
    state.selectedDate = date;
    document.querySelector("#timeline-selection").textContent = date
      ? `${date} · ${state.datasets.filter((dataset) => dataset.date === date).length} layer(s)`
      : `All ${dates.length} imagery dates`;
    updateDatasetVisibility();
    if (persist) persistUiState();
  };
  slider.addEventListener("input", () => selectDate(dates[Number(slider.value)], true));
  document
    .querySelector("#timeline-all")
    .addEventListener("click", () => selectDate(null, true));
  selectDate(selectedDate);
}

async function loadDatasets() {
  setStatus("Loading published raster assets…");
  const response = await fetch(STAC_SEARCH_URL, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ limit: 100 }),
  });
  if (!response.ok) throw new Error(`STAC search returned HTTP ${response.status}`);

  const payload = await response.json();
  const features = Array.isArray(payload.features) ? payload.features : [];
  state.datasets = features
    .map((feature) => ({ feature, asset: findRasterAsset(feature) }))
    .filter(({ asset }) => asset)
    .map(({ feature, asset }) => {
      const kind = datasetKind(feature);
      return {
        feature,
        asset,
        kind,
        date: datasetDate(feature),
        enabled: true,
        layerId: safeLayerId(feature.id),
        tileUrl: tileUrl(asset, kind),
        usesVegetationScale: usesVegetationScale(asset, kind),
      };
    });

  restoreEnabledFeatures(state.datasets, "enabledDatasetIds");
  restoreFeatureOrder(state.datasets, "orderedDatasetIds");
  state.loaded.datasets = true;

  for (const dataset of state.datasets) addDatasetToMap(dataset);
  updateDatasetRenderOrder();
  renderDatasetList();
  bindDatasetSelectionActions();
  renderTimeline();
  updateDatasetVisibility();
  setStatus(
    state.datasets.length
      ? `${state.datasets.length} published raster layer${state.datasets.length === 1 ? "" : "s"} ready.`
      : "Catalog connected; no published raster assets were found.",
  );

  const bounds = state.datasets.map(({ feature }) => featureBounds(feature)).filter(Boolean);
  if (bounds.length) {
    const all = bounds.flat();
    fitMapToBounds([
      Math.min(...all.map(([x]) => x)),
      Math.min(...all.map(([, y]) => y)),
      Math.max(...all.map(([x]) => x)),
      Math.max(...all.map(([, y]) => y)),
    ]);
  }
}

function boundaryLabelViewport() {
  if (!state.map?.getBounds || !state.map?.getCanvas) return null;
  const mapBounds = state.map.getBounds();
  const bounds = [
    mapBounds.getWest(),
    mapBounds.getSouth(),
    mapBounds.getEast(),
    mapBounds.getNorth(),
  ];
  const canvas = state.map.getCanvas();
  const canvasWidth = Math.max(canvas.clientWidth || canvas.width || 1, 1);
  const canvasHeight = Math.max(canvas.clientHeight || canvas.height || 1, 1);
  const horizontalMargin = ((bounds[2] - bounds[0]) * 24) / canvasWidth;
  const verticalMargin = ((bounds[3] - bounds[1]) * 24) / canvasHeight;
  return {
    bounds,
    insetBounds: [
      bounds[0] + horizontalMargin,
      bounds[1] + verticalMargin,
      bounds[2] - horizontalMargin,
      bounds[3] - verticalMargin,
    ],
    preferredOffset: Math.max(horizontalMargin, verticalMargin),
  };
}

function updateUgcsLabelSource() {
  const source = state.map?.getSource(UGCS_LABEL_SOURCE_ID);
  if (!source || !state.boundaries.length) return;
  const selected = state.boundaries
    .filter(({ enabled }) => enabled)
    .map(({ feature }) => feature);
  source.setData({
    type: "FeatureCollection",
    features: ugcsLabelFeatures(
      selected,
      state.boundaries.map(({ feature }) => feature),
      boundaryLabelViewport(),
    ),
  });
}

function scheduleUgcsLabelUpdate() {
  if (state.boundaryLabelUpdateQueued) return;
  state.boundaryLabelUpdateQueued = true;
  const refresh = () => {
    state.boundaryLabelUpdateQueued = false;
    updateUgcsLabelSource();
  };
  if (typeof window.requestAnimationFrame === "function") {
    window.requestAnimationFrame(refresh);
  } else {
    refresh();
  }
}

function updateBoundarySelection() {
  const selected = state.boundaries
    .filter(({ enabled }) => enabled)
    .map(({ feature }) => feature);
  state.map
    .getSource(BOUNDARY_SOURCE_ID)
    .setData({ type: "FeatureCollection", features: selected });
  updateUgcsLabelSource();
  document.querySelector("#boundary-count").textContent =
    `${selected.length}/${state.boundaries.length}`;
}

function syncBoundaryCheckboxes() {
  const selectedBoundaryIds = new Set(
    state.boundaries.filter(({ enabled }) => enabled).map(({ feature }) => feature.id),
  );
  for (const checkbox of document.querySelectorAll("#boundary-list input")) {
    checkbox.checked = selectedBoundaryIds.has(checkbox.dataset.boundaryId);
  }
}

function setAllBoundaries(enabled) {
  for (const boundary of state.boundaries) boundary.enabled = enabled;
  syncBoundaryCheckboxes();
  updateBoundarySelection();
  persistUiState();
}

function appendBoundaryControls(container, boundaries) {
  for (const boundary of boundaries) {
    const label = document.createElement("label");
    label.className = "boundary-control";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = boundary.enabled;
    checkbox.dataset.boundaryId = boundary.feature.id;
    checkbox.addEventListener("change", () => {
      boundary.enabled = checkbox.checked;
      updateBoundarySelection();
      persistUiState();
    });
    const name = document.createElement("span");
    name.textContent =
      boundary.feature.properties?.display_name || boundaryName(boundary.feature);
    label.append(checkbox, name);
    container.append(label);
  }
}

function renderBoundaryList() {
  const list = document.querySelector("#boundary-list");
  list.replaceChildren();
  const ugcsBoundaries = state.boundaries.filter(({ feature }) =>
    UGCS_BOUNDARY_NAMES.has(boundaryName(feature)),
  );
  const otherBoundaries = state.boundaries.filter(
    ({ feature }) => !UGCS_BOUNDARY_NAMES.has(boundaryName(feature)),
  );
  if (ugcsBoundaries.length) {
    const group = document.createElement("details");
    group.className = "boundary-subgroup";
    group.dataset.uiStateKey = "boundary-group:ugcs";
    group.open = true;
    const summary = document.createElement("summary");
    const title = document.createElement("span");
    title.textContent = "UGCS";
    const count = document.createElement("span");
    count.className = "group-count";
    count.textContent = String(ugcsBoundaries.length);
    summary.append(title, count);
    const controls = document.createElement("div");
    controls.className = "boundary-list boundary-subgroup-list";
    appendBoundaryControls(controls, ugcsBoundaries);
    group.append(summary, controls);
    list.append(group);
  }
  appendBoundaryControls(list, otherBoundaries);
  document
    .querySelector("#boundaries-all")
    .addEventListener("click", () => setAllBoundaries(true));
  document
    .querySelector("#boundaries-none")
    .addEventListener("click", () => setAllBoundaries(false));
  document.querySelector("#boundaries-invert").addEventListener("click", () => {
    for (const boundary of state.boundaries) boundary.enabled = !boundary.enabled;
    syncBoundaryCheckboxes();
    updateBoundarySelection();
    persistUiState();
  });
  restoreDisclosureState(list);
  updateBoundarySelection();
}

function addBoundaryLayers(data) {
  const features = displayBoundaryFeatures(data.features);
  state.map.addSource(BOUNDARY_SOURCE_ID, {
    type: "geojson",
    data: { ...data, features },
  });
  state.map.addSource(UGCS_LABEL_SOURCE_ID, {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: ugcsLabelFeatures(features, features, boundaryLabelViewport()),
    },
  });
  addUgcsStipplePattern();
  state.map.addLayer({
    id: UGCS_FILL_LAYER_ID,
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], true],
    paint: {
      "fill-color": ["get", "display_color"],
      "fill-opacity": ["get", "display_fill_opacity"],
    },
  });
  state.map.addLayer({
    id: UGCS_STIPPLE_LAYER_ID,
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], true],
    paint: {
      "fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID,
      "fill-opacity": 0.9,
    },
  });
  state.map.addLayer({
    id: UGCS_BOUNDARY_LINE_LAYER_ID,
    type: "line",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], true],
    paint: {
      "line-color": ["get", "display_color"],
      "line-opacity": 0.9,
      "line-width": 1.5,
    },
  });
  state.map.addLayer({
    id: BOUNDARY_FILL_LAYER_ID,
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], false],
    paint: {
      "fill-color": ["get", "display_color"],
      "fill-opacity": ["get", "display_fill_opacity"],
    },
  });
  state.map.addLayer({
    id: BOUNDARY_LINE_LAYER_ID,
    type: "line",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], false],
    paint: {
      "line-color": ["get", "display_color"],
      "line-opacity": 0.9,
      "line-width": 1.5,
    },
  });
  state.map.addLayer({
    id: BOUNDARY_LABEL_LAYER_ID,
    type: "symbol",
    source: BOUNDARY_SOURCE_ID,
    filter: ["==", ["get", "display_is_ugcs"], false],
    layout: {
      "text-field": ["get", "display_name"],
      "text-size": 11,
      "text-allow-overlap": false,
      visibility: "visible",
    },
    paint: {
      "text-color": "#eef6ef",
      "text-halo-color": "#10231f",
      "text-halo-width": 1.5,
    },
  });
  state.map.addLayer({
    id: UGCS_BOUNDARY_LABEL_LAYER_ID,
    type: "symbol",
    source: UGCS_LABEL_SOURCE_ID,
    layout: {
      "text-field": ["get", "display_name"],
      "text-font": ["Open Sans Italic", "Arial Unicode MS Regular"],
      "text-size": 12,
      "text-anchor": ["get", "display_text_anchor"],
      "text-allow-overlap": false,
      visibility: "visible",
    },
    paint: {
      "text-color": "#f7f0ff",
      "text-halo-color": "#10231f",
      "text-halo-width": 1.5,
    },
  });

  state.boundaries = features
    .map((feature) => ({ feature, enabled: true }))
    .sort((left, right) =>
      String(left.feature.properties?.boundary_name).localeCompare(
        String(right.feature.properties?.boundary_name),
        undefined,
        { numeric: true },
      ),
    );
  restoreEnabledFeatures(state.boundaries, "enabledBoundaryIds");
  state.loaded.boundaries = true;
  updateDatasetRenderOrder();
  renderBoundaryList();
  updateUgcsLabelSource();
  if (!state.datasets.length) fitMapToBounds(data.bbox);
}

async function loadBoundaries() {
  const response = await fetch(BOUNDARY_GEOJSON_URL);
  if (!response.ok) throw new Error(`Boundary layer returned HTTP ${response.status}`);
  const data = await response.json();
  if (data.type !== "FeatureCollection" || !Array.isArray(data.features)) {
    throw new Error("Boundary layer returned invalid GeoJSON");
  }
  addBoundaryLayers(data);
  return data.features.length;
}

function updateSensorVisibility() {
  const visible = document.querySelector("#sensors-toggle").checked;
  state.map.setLayoutProperty(
    SENSOR_CIRCLE_LAYER_ID,
    "visibility",
    visible ? "visible" : "none",
  );
  updateSensorLabelVisibility();
}

function sensorLabelScaleMeters(latitude, zoom) {
  const metersPerPixel =
    (EARTH_CIRCUMFERENCE_METERS * Math.cos((latitude * Math.PI) / 180)) / 2 ** (zoom + 8);
  return metersPerPixel * SENSOR_LABEL_REFERENCE_PIXELS;
}

function sensorLabelsVisibleAtScale(latitude, zoom) {
  return sensorLabelScaleMeters(latitude, zoom) <= SENSOR_LABEL_MAX_SCALE_METERS;
}

function updateSensorLabelVisibility() {
  if (!state.map.getLayer(SENSOR_LABEL_LAYER_ID)) return;
  const center = state.map.getCenter();
  const visible =
    document.querySelector("#sensors-toggle").checked &&
    sensorLabelsVisibleAtScale(center.lat, state.map.getZoom());
  state.map.setLayoutProperty(
    SENSOR_LABEL_LAYER_ID,
    "visibility",
    visible ? "visible" : "none",
  );
}

function sensorBlock(feature) {
  return String(feature.properties?.block_id || "").trim() || "Unassigned";
}

function sensorName(feature) {
  return (
    feature.properties?.sensor_name ||
    feature.properties?.influx_device_id ||
    feature.properties?.sensor_id ||
    "Unnamed sensor"
  );
}

function updateSensorSelection() {
  const selected = state.sensors.filter(({ enabled }) => enabled);
  state.map.getSource(SENSOR_SOURCE_ID).setData({
    type: "FeatureCollection",
    features: selected.map(({ feature }) => feature),
  });
  document.querySelector("#sensor-count").textContent =
    `${selected.length}/${state.sensors.length}`;
  document.querySelector("#sensor-selection-meta").textContent =
    `${selected.length} of ${state.sensors.length} sensors selected`;

  for (const count of document.querySelectorAll("[data-sensor-block-count]")) {
    const block = count.dataset.sensorBlockCount;
    const sensors = state.sensors.filter(({ feature }) => sensorBlock(feature) === block);
    count.textContent = `${sensors.filter(({ enabled }) => enabled).length}/${sensors.length}`;
  }
}

function syncSensorCheckboxes() {
  const selectedSensorIds = new Set(
    state.sensors.filter(({ enabled }) => enabled).map(({ feature }) => feature.id),
  );
  for (const checkbox of document.querySelectorAll("#sensor-list input")) {
    checkbox.checked = selectedSensorIds.has(checkbox.dataset.sensorId);
  }
}

function setAllSensors(enabled) {
  for (const sensor of state.sensors) sensor.enabled = enabled;
  syncSensorCheckboxes();
  updateSensorSelection();
  persistUiState();
}

function appendSensorControls(container, sensors) {
  for (const sensor of sensors) {
    const label = document.createElement("label");
    label.className = "sensor-control";
    label.htmlFor = sensor.controlId;
    const checkbox = document.createElement("input");
    checkbox.id = sensor.controlId;
    checkbox.type = "checkbox";
    checkbox.checked = sensor.enabled;
    checkbox.dataset.sensorId = sensor.feature.id;
    checkbox.addEventListener("change", () => {
      sensor.enabled = checkbox.checked;
      updateSensorSelection();
      persistUiState();
    });
    const content = document.createElement("span");
    const name = document.createElement("span");
    name.className = "dataset-name";
    name.textContent = sensorName(sensor.feature);
    const meta = document.createElement("span");
    meta.className = "dataset-meta";
    meta.textContent =
      sensor.feature.properties?.description || sensor.feature.properties?.label || "";
    content.append(name, meta);
    label.append(checkbox, content);
    container.append(label);
  }
}

function renderSensorList() {
  const list = document.querySelector("#sensor-list");
  list.replaceChildren();
  const sensorsByBlock = new Map();
  for (const sensor of state.sensors) {
    const block = sensorBlock(sensor.feature);
    if (!sensorsByBlock.has(block)) sensorsByBlock.set(block, []);
    sensorsByBlock.get(block).push(sensor);
  }

  for (const [block, sensors] of [...sensorsByBlock.entries()].sort(([left], [right]) =>
    left.localeCompare(right, undefined, { numeric: true }),
  )) {
    const group = document.createElement("details");
    group.className = "sensor-subgroup";
    group.dataset.uiStateKey = `sensor-block:${block}`;
    const summary = document.createElement("summary");
    const title = document.createElement("span");
    title.textContent = block;
    const count = document.createElement("span");
    count.className = "group-count";
    count.dataset.sensorBlockCount = block;
    summary.append(title, count);
    const controls = document.createElement("div");
    controls.className = "sensor-list sensor-subgroup-list";
    appendSensorControls(controls, sensors);
    group.append(summary, controls);
    list.append(group);
  }
  restoreDisclosureState(list);
}

function addSensorLayer(data) {
  state.map.addSource(SENSOR_SOURCE_ID, { type: "geojson", data });
  state.map.addLayer({
    id: SENSOR_CIRCLE_LAYER_ID,
    type: "circle",
    source: SENSOR_SOURCE_ID,
    paint: {
      "circle-color": "#f6c453",
      "circle-opacity": 0.95,
      "circle-radius": 5,
      "circle-stroke-color": "#10231f",
      "circle-stroke-width": 1.5,
    },
  });
  state.map.addLayer({
    id: SENSOR_LABEL_LAYER_ID,
    type: "symbol",
    source: SENSOR_SOURCE_ID,
    layout: {
      "text-field": ["get", "label"],
      "text-size": 11,
      "text-offset": [0, 1.1],
      "text-anchor": "top",
      "text-allow-overlap": false,
      visibility: "none",
    },
    paint: {
      "text-color": "#fff4c9",
      "text-halo-color": "#10231f",
      "text-halo-width": 1.5,
    },
  });
  state.sensors = data.features
    .map((feature, index) => ({
      feature,
      enabled: true,
      controlId: `sensor-control-${index}`,
    }))
    .sort((left, right) =>
      sensorName(left.feature).localeCompare(sensorName(right.feature), undefined, {
        numeric: true,
      }),
    );
  restoreEnabledFeatures(state.sensors, "enabledSensorIds");
  const sensorToggle = document.querySelector("#sensors-toggle");
  if (typeof state.persistedUiState.sensorsVisible === "boolean") {
    sensorToggle.checked = state.persistedUiState.sensorsVisible;
  }
  state.loaded.sensors = true;
  renderSensorList();
  sensorToggle.addEventListener("change", () => {
    updateSensorVisibility();
    persistUiState();
  });
  document.querySelector("#sensors-all").addEventListener("click", () => setAllSensors(true));
  document
    .querySelector("#sensors-none")
    .addEventListener("click", () => setAllSensors(false));
  document.querySelector("#sensors-invert").addEventListener("click", () => {
    for (const sensor of state.sensors) sensor.enabled = !sensor.enabled;
    syncSensorCheckboxes();
    updateSensorSelection();
    persistUiState();
  });
  updateSensorSelection();
  updateSensorLabelVisibility();
}

async function loadSensors() {
  const response = await fetch(SENSOR_GEOJSON_URL);
  if (!response.ok) throw new Error(`Sensor layer returned HTTP ${response.status}`);
  const data = await response.json();
  if (data.type !== "FeatureCollection" || !Array.isArray(data.features)) {
    throw new Error("Sensor layer returned invalid GeoJSON");
  }
  addSensorLayer(data);
  return data.features.length;
}

async function loadMapLayers() {
  setStatus("Loading map layers…");
  let rasterCount = 0;
  let boundaryCount = 0;
  let sensorCount = 0;
  const errors = [];

  try {
    await loadDatasets();
    rasterCount = state.datasets.length;
  } catch (error) {
    console.error(error);
    errors.push(error.message);
  }

  try {
    boundaryCount = await loadBoundaries();
  } catch (error) {
    console.error(error);
    errors.push(error.message);
    document.querySelector("#boundaries-group").hidden = true;
  }

  try {
    sensorCount = await loadSensors();
  } catch (error) {
    console.error(error);
    errors.push(error.message);
    document.querySelector("#sensors-group").hidden = true;
  }

  if (errors.length) {
    setStatus(`Map layer warning: ${errors.join("; ")}`, "error");
    document.querySelector("#empty-state").hidden = rasterCount > 0;
    return;
  }
  setStatus(
    `${rasterCount} published raster layer${rasterCount === 1 ? "" : "s"}, ${boundaryCount} vineyard boundaries, and ${sensorCount} sensor points ready.`,
  );
}

function createMap() {
  restoreDisclosureState();
  const viewport = savedViewport();
  state.map = new maplibregl.Map({
    container: "map",
    center: viewport?.center || DEFAULT_CENTER,
    zoom: viewport?.zoom || DEFAULT_ZOOM,
    style: {
      version: 8,
      sources: {
        osm: {
          type: "raster",
          tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
          tileSize: 256,
          attribution: "© OpenStreetMap contributors",
        },
      },
      layers: [{ id: "osm", type: "raster", source: "osm" }],
    },
  });
  state.map.addControl(new maplibregl.NavigationControl(), "top-right");
  state.map.addControl(
    new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }),
    "bottom-left",
  );
  state.map.addControl(createVegetationScaleLegendControl(), "bottom-left");
  state.map.on("move", scheduleUgcsLabelUpdate);
  state.map.on("resize", scheduleUgcsLabelUpdate);
  state.map.on("moveend", updateSensorLabelVisibility);
  state.map.on("moveend", persistUiState);
  state.map.on("zoomend", updateSensorLabelVisibility);
  state.map.on("load", () => loadMapLayers());
}

window.addEventListener("DOMContentLoaded", createMap);
