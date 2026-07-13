/* global maplibregl */

const STAC_SEARCH_URL = "/stac/search";
const TITILER_URL = "/titiler";
const DEFAULT_CENTER = [-122.9, 38.45];
const DEFAULT_ZOOM = 12;

const state = {
  datasets: [],
  map: null,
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

function formatDatasetName(feature) {
  const title = feature.properties?.title || feature.id;
  return title.replace(/^derived-/, "").replaceAll("-", " ");
}

function tileUrl(asset, kind) {
  const params = new URLSearchParams({ url: asset.href });
  const isRgbProduct = /(?:\.rgb\.|rgb)/i.test(asset.href);
  if (kind === "ndvi" && !isRgbProduct) {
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

function renderDatasetList() {
  const list = document.querySelector("#dataset-list");
  const empty = document.querySelector("#empty-state");
  const count = document.querySelector("#dataset-count");
  list.replaceChildren();
  count.textContent = String(state.datasets.length);
  empty.hidden = state.datasets.length > 0;

  for (const dataset of state.datasets) {
    const card = document.createElement("div");
    card.className = "dataset-card";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = dataset.layerId;
    checkbox.checked = true;
    checkbox.addEventListener("change", () => {
      state.map.setLayoutProperty(
        dataset.layerId,
        "visibility",
        checkbox.checked ? "visible" : "none",
      );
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
    list.append(card);
  }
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
        layerId: safeLayerId(feature.id),
        tileUrl: tileUrl(asset, kind),
      };
    });

  for (const dataset of state.datasets) addDatasetToMap(dataset);
  renderDatasetList();
  setStatus(
    state.datasets.length
      ? `${state.datasets.length} published raster layer${state.datasets.length === 1 ? "" : "s"} ready.`
      : "Catalog connected; no published raster assets were found.",
  );

  const bounds = state.datasets.map(({ feature }) => featureBounds(feature)).filter(Boolean);
  if (bounds.length) {
    const all = bounds.flat();
    state.map.fitBounds(
      [
        [Math.min(...all.map(([x]) => x)), Math.min(...all.map(([, y]) => y))],
        [Math.max(...all.map(([x]) => x)), Math.max(...all.map(([, y]) => y))],
      ],
      { padding: 48, maxZoom: 15, duration: 0 },
    );
  }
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
  state.map.on("load", () =>
    loadDatasets().catch((error) => {
      console.error(error);
      setStatus(`Map services unavailable: ${error.message}`, "error");
      document.querySelector("#empty-state").hidden = false;
    }),
  );
}

window.addEventListener("DOMContentLoaded", createMap);
