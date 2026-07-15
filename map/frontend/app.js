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
const SENSOR_CIRCLE_LAYER_ID = "ihv-sensor-points";
const DEFAULT_CENTER = [-122.9, 38.45];
const DEFAULT_ZOOM = 12;
const BOUNDARY_DISPLAY_NAMES = {
  "Big 1/Still boundary": "Big 1",
  "Big 2/Still boundary": "Big 2",
  "Big 3/Still boundary": "Big 3",
  "Big 4/Still boundary": "Big 4",
  "C High PG boundary": "Ca/Cb/Cc",
};
const UGCS_BOUNDARY_NAMES = new Set(Object.keys(BOUNDARY_DISPLAY_NAMES));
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
  datasets: [],
  map: null,
  selectedDate: null,
};

const DATASET_LABELS = {
  rgb: "RGB",
  multispectral: "Multispectral",
  ndvi: "Vegetation indices",
};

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

function tileUrl(asset, kind) {
  const params = new URLSearchParams({ url: asset.href });
  const isRgbProduct = /(?:\.rgb\.|rgb)/i.test(asset.href);
  if (kind === "multispectral" && !isRgbProduct) {
    params.set("expression", "(b3-b1)/(b3+b1)");
    params.set("nodata", "0");
    params.set("rescale", "-1,1");
    params.set("colormap_name", "rdylgn");
  }
  if (kind === "ndvi" && !isRgbProduct) {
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

function displayBoundaryFeature(feature) {
  return {
    ...feature,
    properties: {
      ...feature.properties,
      display_name: BOUNDARY_DISPLAY_NAMES[boundaryName(feature)] || boundaryName(feature),
    },
  };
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

function updateDatasetVisibility() {
  for (const dataset of state.datasets) {
    const visible =
      dataset.enabled && (!state.selectedDate || dataset.date === state.selectedDate);
    state.map.setLayoutProperty(dataset.layerId, "visibility", visible ? "visible" : "none");
  }
}

function renderDatasetList() {
  const list = document.querySelector("#dataset-list");
  const empty = document.querySelector("#empty-state");
  const count = document.querySelector("#dataset-count");
  list.replaceChildren();
  count.textContent = String(state.datasets.length);
  empty.hidden = state.datasets.length > 0;

  for (const kind of ["rgb", "multispectral", "ndvi"]) {
    const datasets = state.datasets.filter((dataset) => dataset.kind === kind);
    if (!datasets.length) continue;
    const group = document.createElement("details");
    group.className = "layer-group";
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
      checkbox.addEventListener("change", () => {
        dataset.enabled = checkbox.checked;
        updateDatasetVisibility();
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
}

function renderTimeline() {
  const dates = [...new Set(state.datasets.map(({ date }) => date).filter(Boolean))].sort();
  const timeline = document.querySelector("#timeline");
  if (!dates.length) return;
  timeline.hidden = false;
  const slider = document.querySelector("#timeline-slider");
  slider.max = String(dates.length - 1);
  slider.value = String(dates.length - 1);
  const dateTrack = document.querySelector("#timeline-dates");
  dateTrack.replaceChildren();
  for (const date of dates) {
    const marker = document.createElement("span");
    marker.title = date;
    marker.setAttribute("aria-label", `Imagery available ${date}`);
    dateTrack.append(marker);
  }
  const selectDate = (date) => {
    state.selectedDate = date;
    document.querySelector("#timeline-selection").textContent = date
      ? `${date} · ${state.datasets.filter((dataset) => dataset.date === date).length} layer(s)`
      : `All ${dates.length} imagery dates`;
    updateDatasetVisibility();
  };
  slider.addEventListener("input", () => selectDate(dates[Number(slider.value)]));
  document.querySelector("#timeline-all").addEventListener("click", () => selectDate(null));
  selectDate(null);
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
      };
    });

  for (const dataset of state.datasets) addDatasetToMap(dataset);
  renderDatasetList();
  renderTimeline();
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

function updateBoundarySelection() {
  const selected = state.boundaries
    .filter(({ enabled }) => enabled)
    .map(({ feature }) => feature);
  state.map
    .getSource(BOUNDARY_SOURCE_ID)
    .setData({ type: "FeatureCollection", features: selected });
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
  document
    .querySelector("#boundaries-clear")
    .addEventListener("click", () => setAllBoundaries(false));
  document.querySelector("#boundaries-invert").addEventListener("click", () => {
    for (const boundary of state.boundaries) boundary.enabled = !boundary.enabled;
    syncBoundaryCheckboxes();
    updateBoundarySelection();
  });
  updateBoundarySelection();
}

function addBoundaryLayers(data) {
  const features = data.features.map(displayBoundaryFeature);
  state.map.addSource(BOUNDARY_SOURCE_ID, {
    type: "geojson",
    data: { ...data, features },
  });
  state.map.addLayer({
    id: BOUNDARY_FILL_LAYER_ID,
    type: "fill",
    source: BOUNDARY_SOURCE_ID,
    paint: {
      "fill-color": "#a8d9b2",
      "fill-opacity": 0.08,
    },
  });
  state.map.addLayer({
    id: BOUNDARY_LINE_LAYER_ID,
    type: "line",
    source: BOUNDARY_SOURCE_ID,
    paint: {
      "line-color": "#ccebd1",
      "line-opacity": 0.9,
      "line-width": 1.5,
    },
  });
  state.map.addLayer({
    id: BOUNDARY_LABEL_LAYER_ID,
    type: "symbol",
    source: BOUNDARY_SOURCE_ID,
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

  state.boundaries = features
    .map((feature) => ({ feature, enabled: true }))
    .sort((left, right) =>
      String(left.feature.properties?.boundary_name).localeCompare(
        String(right.feature.properties?.boundary_name),
        undefined,
        { numeric: true },
      ),
    );
  renderBoundaryList();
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
  document.querySelector("#sensor-count").textContent = String(data.features.length);
  document.querySelector("#sensors-toggle").addEventListener("change", updateSensorVisibility);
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
  state.map = new maplibregl.Map({
    container: "map",
    center: DEFAULT_CENTER,
    zoom: DEFAULT_ZOOM,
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
  state.map.on("load", () => loadMapLayers());
}

window.addEventListener("DOMContentLoaded", createMap);
