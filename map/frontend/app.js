/* global maplibregl */

const STAC_SEARCH_URL = "/stac/search";
const TITILER_URL = "/titiler";
const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";
const BOUNDARY_SOURCE_ID = "ihv-boundaries";
const BOUNDARY_FILL_LAYER_ID = "ihv-boundary-fill";
const BOUNDARY_LINE_LAYER_ID = "ihv-boundary-lines";
const BOUNDARY_LABEL_LAYER_ID = "ihv-boundary-labels";
const DEFAULT_CENTER = [-122.9, 38.45];
const DEFAULT_ZOOM = 12;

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
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return "Date unknown";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    new Date(datetime),
  );
}

function datasetDate(feature) {
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return null;
  const date = new Date(datetime);
  return Number.isNaN(date.valueOf()) ? null : date.toISOString().slice(0, 10);
}

function formatDatasetName(feature) {
  const title = feature.properties?.title || feature.id;
  return title.replace(/^derived-/, "").replaceAll("-", " ");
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

function setAllBoundaries(enabled) {
  for (const boundary of state.boundaries) boundary.enabled = enabled;
  for (const checkbox of document.querySelectorAll("#boundary-list input")) {
    checkbox.checked = enabled;
  }
  updateBoundarySelection();
}

function renderBoundaryList() {
  const list = document.querySelector("#boundary-list");
  list.replaceChildren();
  for (const boundary of state.boundaries) {
    const label = document.createElement("label");
    label.className = "boundary-control";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = boundary.enabled;
    checkbox.addEventListener("change", () => {
      boundary.enabled = checkbox.checked;
      updateBoundarySelection();
    });
    const name = document.createElement("span");
    name.textContent = boundary.feature.properties?.boundary_name || "Unnamed block";
    label.append(checkbox, name);
    list.append(label);
  }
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
    for (const [index, checkbox] of [
      ...document.querySelectorAll("#boundary-list input"),
    ].entries()) {
      checkbox.checked = state.boundaries[index].enabled;
    }
    updateBoundarySelection();
  });
  updateBoundarySelection();
}

function addBoundaryLayers(data) {
  state.map.addSource(BOUNDARY_SOURCE_ID, { type: "geojson", data });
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
      "text-field": ["get", "boundary_name"],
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

  state.boundaries = data.features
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

async function loadMapLayers() {
  setStatus("Loading map layers…");
  let rasterCount = 0;
  let boundaryCount = 0;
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

  if (errors.length) {
    setStatus(`Map layer warning: ${errors.join("; ")}`, "error");
    document.querySelector("#empty-state").hidden = rasterCount > 0;
    return;
  }
  setStatus(
    `${rasterCount} published raster layer${rasterCount === 1 ? "" : "s"} and ${boundaryCount} vineyard boundaries ready.`,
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
