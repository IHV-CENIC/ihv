"""Regression tests for the first MapLibre/TiTiler deployment slice."""

import json
from pathlib import Path
import subprocess

import yaml

from map.ingestion.sensors import sensor_records_from_csv


ROOT = Path(__file__).parents[1]


def _yaml_documents(path: str) -> list[dict]:
    return [doc for doc in yaml.safe_load_all((ROOT / path).read_text()) if doc]


def test_local_map_stack_wires_titiler_and_frontend_to_existing_catalog() -> None:
    compose = yaml.safe_load((ROOT / "map/docker-compose.yml").read_text())
    services = compose["services"]

    assert services["titiler"]["image"] == "ghcr.io/developmentseed/titiler:2.0.5"
    assert services["frontend"]["ports"] == ["127.0.0.1:4173:8080"]
    assert (
        "./frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro"
        in services["frontend"]["volumes"]
    )
    assert services["frontend"]["image"] == "nginxinc/nginx-unprivileged:1.27-alpine"
    assert "stac-api" in services["frontend"]["depends_on"]
    assert "titiler" in services["frontend"]["depends_on"]


def test_titiler_manifest_has_internal_service_and_optional_s3_credentials() -> None:
    documents = _yaml_documents("map/k8s/titiler.yaml")
    deployment = next(doc for doc in documents if doc["kind"] == "Deployment")
    service = next(doc for doc in documents if doc["kind"] == "Service")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    env = {item["name"]: item for item in container["env"]}

    assert container["image"] == "ghcr.io/developmentseed/titiler:2.0.5"
    assert service["metadata"]["name"] == "map-titiler"
    assert service["spec"]["ports"][0]["port"] == 8000
    assert env["AWS_S3_ENDPOINT"]["valueFrom"]["secretKeyRef"]["optional"] is True
    assert env["AWS_ACCESS_KEY_ID"]["valueFrom"]["secretKeyRef"]["optional"] is True
    assert container["readinessProbe"]["httpGet"]["path"] == "/"


def test_frontend_manifest_proxies_catalog_and_titiler_on_one_origin() -> None:
    documents = _yaml_documents("map/k8s/map-frontend.yaml")
    deployment = next(doc for doc in documents if doc["kind"] == "Deployment")
    config = next(doc for doc in documents if doc["kind"] == "ConfigMap")
    ingress = next(doc for doc in documents if doc["kind"] == "Ingress")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    default_conf = config["data"]["default.conf"]

    assert "proxy_pass http://map-stac-api:8080/;" in default_conf
    assert "proxy_pass http://map-titiler:8000/;" in default_conf
    assert (
        deployment["spec"]["template"]["spec"]["volumes"][0]["configMap"]["name"]
        == "map-frontend-static"
    )
    assert ingress["spec"]["rules"][0]["host"] == "map-ihv-cenic.nrp-nautilus.io"
    assert container["securityContext"]["runAsNonRoot"] is True


def test_frontend_discovers_http_rasters_and_builds_titiler_tiles() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()

    assert 'const STAC_SEARCH_URL = "/stac/search";' in app
    assert 'const TITILER_URL = "/titiler";' in app
    assert "Object.values(feature.assets || {}).find(assetIsRaster)" in app
    assert "/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?" in app
    assert 'kind === "multispectral"' in app
    assert 'params.set("expression", "(b3-b1)/(b3+b1)")' in app
    assert 'params.set("nodata", "0")' in app
    assert 'params.set("colormap_name", "rdylgn")' in app
    assert "feature.bbox" in app
    assert "bounds: dataset.feature.bbox" in app
    assert "connect-src 'self' https://tile.openstreetmap.org" in index


def test_frontend_serves_and_toggles_current_vineyard_boundaries() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()

    assert 'const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";' in app
    assert 'type: "geojson"' in app
    assert "id: BOUNDARY_FILL_LAYER_ID" in app
    assert "id: BOUNDARY_LABEL_LAYER_ID" in app
    assert 'id="boundary-list"' in index
    assert 'id="boundaries-all"' in index
    assert 'id="boundaries-none"' in index
    assert 'id="boundaries-invert"' in index
    assert 'id="boundaries-clear"' not in index
    assert 'querySelector("#boundaries-clear")' not in app
    assert "getSource(BOUNDARY_SOURCE_ID)" in app
    assert ".setData(" in app
    assert "--from-file=boundaries.geojson=" in deploy


def test_frontend_groups_and_renames_the_ugcs_boundaries() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    payload = json.loads((ROOT / "map/frontend/boundaries.geojson").read_text())

    expected_names = {
        "Big 1/Still boundary": "Big 1",
        "Big 2/Still boundary": "Big 2",
        "Big 3/Still boundary": "Big 3",
        "Big 4/Still boundary": "Big 4",
        "C High PG boundary": "Ca/Cb/Cc",
    }
    boundary_names = {
        feature["properties"]["boundary_name"] for feature in payload["features"]
    }

    assert boundary_names >= set(expected_names)
    assert "const UGCS_BOUNDARY_NAMES" in app
    assert "function boundaryColor(name, unavailable" in app
    assert "function displayBoundaryFeatures(features)" in app
    assert "function ugcsLabelFeatures(features, allFeatures" in app
    assert (
        "function pointInsideBigOneOutsideOtherBoundaries(bigOne, boundaries, viewport" in app
    )
    assert "function exteriorBoundaryLabelPoint(feature, boundaries, viewport" in app
    assert "function nearestVisibleExteriorLabelPoint(feature, boundaries, viewport)" in app
    assert "function boundaryLabelViewport()" in app
    assert 'state.map.on("move", scheduleUgcsLabelUpdate)' in app
    assert 'state.map.on("resize", scheduleUgcsLabelUpdate)' in app
    assert "id: UGCS_FILL_LAYER_ID" in app
    assert "id: UGCS_STIPPLE_LAYER_ID" in app
    assert "id: UGCS_BOUNDARY_LINE_LAYER_ID" in app
    assert "id: UGCS_BOUNDARY_LABEL_LAYER_ID" in app
    assert 'title.textContent = "UGCS"' in app
    assert 'className = "boundary-subgroup"' in app
    assert '["get", "display_name"]' in app
    assert '["get", "display_color"]' in app
    assert '["get", "display_fill_opacity"]' in app
    assert '"fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID' in app
    assert '"text-font": ["Open Sans Italic", "Arial Unicode MS Regular"]' in app
    assert app.index("id: UGCS_FILL_LAYER_ID") < app.index("id: BOUNDARY_FILL_LAYER_ID")
    assert app.index("id: UGCS_BOUNDARY_LINE_LAYER_ID") < app.index(
        "id: BOUNDARY_LINE_LAYER_ID"
    )
    for canonical_name, display_name in expected_names.items():
        assert f'"{canonical_name}": "{display_name}"' in app


def test_frontend_assigns_stable_colors_and_opacity_to_boundaries() -> None:
    script = """
const fs = require("node:fs");
const vm = require("node:vm");
const context = { window: { addEventListener() {} } };
vm.createContext(context);
vm.runInContext(fs.readFileSync("map/frontend/app.js", "utf8"), context);
const source = JSON.parse(fs.readFileSync("map/frontend/boundaries.geojson", "utf8")).features;
const features = context.displayBoundaryFeatures(source);
const bounds = features.map(context.boundaryBounds);
const block = features.find((feature) => feature.properties.boundary_name === "B North");
const ugcs = features.find(
  (feature) => feature.properties.boundary_name === "Big 1/Still boundary",
);
const bigOne = ugcs;
let collisions = 0;
for (let left = 0; left < features.length; left += 1) {
  for (let right = left + 1; right < features.length; right += 1) {
    if (!context.boundariesAreAdjacent(bounds[left], bounds[right])) continue;
    if (features[left].properties.display_color === features[right].properties.display_color) {
      collisions += 1;
    }
  }
}
const ugcsLabels = context.ugcsLabelFeatures(features, features);
const caCbCc = ugcsLabels.find((label) => label.properties.display_name === "Ca/Cb/Cc");
const bigLabels = ugcsLabels.filter((label) => label !== caCbCc);
const bigTwo = features.find((feature) => feature.properties.display_name === "Big 2");
const [bigTwoMinX, bigTwoMinY, bigTwoMaxX, bigTwoMaxY] = context.boundaryBounds(bigTwo);
const viewport = {
  bounds: [bigTwoMinX - 0.002, bigTwoMinY - 0.002, bigTwoMaxX + 0.002, bigTwoMaxY + 0.002],
  insetBounds: [
    bigTwoMinX - 0.0018,
    bigTwoMinY - 0.0018,
    bigTwoMaxX + 0.0018,
    bigTwoMaxY + 0.0018,
  ],
  preferredOffset: 0.00003,
};
const viewportLabels = context.ugcsLabelFeatures(features, features, viewport);
const bigTwoViewportLabel = viewportLabels.find(
  (label) => label.properties.display_name === "Big 2",
);
console.log(JSON.stringify({
  colors: features.map((feature) => feature.properties.display_color),
  block: block.properties,
  ugcs: ugcs.properties,
  collisions,
  ugcsLabels,
  bigLabelsOutsideAllBoundaries: bigLabels.every((label) =>
    features.every(
      (feature) =>
        !context.geometryContainsPoint(feature.geometry, label.geometry.coordinates),
    ),
  ),
  caCbCcInsideBigOne: context.geometryContainsPoint(
    bigOne.geometry,
    caCbCc.geometry.coordinates,
  ),
  caCbCcOutsideEveryOtherBoundary: features
    .filter((feature) => feature !== bigOne)
    .every(
      (feature) =>
        !context.geometryContainsPoint(feature.geometry, caCbCc.geometry.coordinates),
    ),
  bigTwoVisible: context.boundaryIntersectsBounds(bigTwo, viewport.bounds),
  bigTwoLabelOnScreen: context.pointIsWithinBounds(
    bigTwoViewportLabel.geometry.coordinates,
    viewport.insetBounds,
  ),
}));
"""

    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    checks = json.loads(result.stdout)
    block = checks["block"]
    ugcs = checks["ugcs"]

    assert block["display_fill_opacity"] == 0.5
    assert ugcs["display_fill_opacity"] == 0.1
    assert block["display_color"].startswith("#")
    assert checks["collisions"] == 0
    assert len(checks["ugcsLabels"]) == 5
    assert checks["bigLabelsOutsideAllBoundaries"] is True
    assert checks["caCbCcInsideBigOne"] is True
    assert checks["caCbCcOutsideEveryOtherBoundary"] is True
    assert checks["bigTwoVisible"] is True
    assert checks["bigTwoLabelOnScreen"] is True
    assert all(
        label["geometry"]["type"] == "Point" for label in checks["ugcsLabels"]
    )


def test_frontend_serves_the_verified_sensor_locations() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()
    payload = json.loads((ROOT / "map/frontend/sensors.geojson").read_text())

    assert 'const SENSOR_GEOJSON_URL = "/sensors.geojson";' in app
    assert "id: SENSOR_CIRCLE_LAYER_ID" in app
    assert "id: SENSOR_LABEL_LAYER_ID" in app
    assert 'const SENSOR_LABEL_LAYER_ID = "ihv-sensor-labels";' in app
    assert '"text-field": ["get", "label"]' in app
    assert "function updateSensorLabelVisibility()" in app
    assert 'state.map.on("zoomend", updateSensorLabelVisibility)' in app
    assert 'id="sensors-group"' in index
    assert 'id="sensors-toggle"' in index
    assert 'id="sensors-all"' in index
    assert 'id="sensors-none"' in index
    assert 'id="sensors-invert"' in index
    assert 'id="sensor-list"' in index
    assert 'id="sensor-selection-meta"' in index
    assert "function renderSensorList()" in app
    assert 'className = "sensor-subgroup"' in app
    assert "dataset.sensorBlockCount" in app
    assert "function updateSensorSelection()" in app
    assert "getSource(SENSOR_SOURCE_ID).setData" in app
    assert "--from-file=sensors.geojson=" in deploy
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 40
    assert all(feature["geometry"]["type"] == "Point" for feature in payload["features"])
    assert all(feature["properties"]["influx_device_id"] for feature in payload["features"])
    assert all(feature["properties"]["label"] for feature in payload["features"])
    assert {feature["id"] for feature in payload["features"]} == {
        record["sensor_id"] for record in sensor_records_from_csv()
    }
    assert {feature["properties"]["block_id"] for feature in payload["features"]} == {
        "B North",
        "Ca",
        "Cc",
        "F",
        "I",
        "Office",
        "P",
    }


def test_frontend_adds_a_bottom_left_vegetation_scale_legend() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    styles = (ROOT / "map/frontend/styles.css").read_text()

    assert "function usesVegetationScale(asset, kind)" in app
    assert "function createVegetationScaleLegendControl()" in app
    assert 'container.id = "vegetation-scale-legend"' in app
    assert 'new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" })' in app
    assert 'state.map.addControl(createVegetationScaleLegendControl(), "bottom-left")' in app
    assert 'for (const label of ["Low −1", "0", "High +1"])' in app
    assert "dataset.usesVegetationScale" in app
    assert ".maplibregl-ctrl.map-scale-legend" in styles
    assert ".map-scale-legend-ramp" in styles
    assert "linear-gradient(" in styles


def test_frontend_only_shows_the_vegetation_scale_for_index_tiles() -> None:
    script = """
const fs = require("node:fs");
const vm = require("node:vm");
const context = { URLSearchParams, window: { addEventListener() {} } };
vm.createContext(context);
vm.runInContext(fs.readFileSync("map/frontend/app.js", "utf8"), context);
const spectral = { href: "https://example.test/orthophoto.tif" };
const rgb = { href: "https://example.test/orthomosaic.rgb.tif" };
console.log(JSON.stringify({
  multispectral: context.usesVegetationScale(spectral, "multispectral"),
  ndvi: context.usesVegetationScale(spectral, "ndvi"),
  rgb: context.usesVegetationScale(rgb, "multispectral"),
  tile: context.tileUrl(spectral, "multispectral"),
  block: context.sensorBlock({ properties: { block_id: "Ca" } }),
  unassigned: context.sensorBlock({ properties: {} }),
  scaleAt17: context.sensorLabelScaleMeters(38.45, 17),
  scaleAt16: context.sensorLabelScaleMeters(38.45, 16),
  labelsAt17: context.sensorLabelsVisibleAtScale(38.45, 17),
  labelsAt16: context.sensorLabelsVisibleAtScale(38.45, 16),
}));
"""

    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    checks = json.loads(result.stdout)

    assert checks["multispectral"] is True
    assert checks["ndvi"] is True
    assert checks["rgb"] is False
    assert "expression=%28b3-b1%29%2F%28b3%2Bb1%29" in checks["tile"]
    assert "colormap_name=rdylgn" in checks["tile"]
    assert checks["block"] == "Ca"
    assert checks["unassigned"] == "Unassigned"
    assert checks["scaleAt17"] < 100
    assert checks["scaleAt16"] > 100
    assert checks["labelsAt17"] is True
    assert checks["labelsAt16"] is False


def test_frontend_formats_generated_raster_layer_names_and_dates() -> None:
    features = [
        {
            "id": "derived-rgb-20260601-pix4d-orthomosaic",
            "properties": {
                "ihv:modality": "rgb",
                "ihv:source": "Pix4Dfields",
                "start_datetime": "2026-06-01T00:00:00Z",
            },
        },
        {
            "id": "derived-odm-ca-202602081133-001",
            "properties": {
                "ihv:block_id": "Ca",
                "ihv:modality": "multispectral_orthomosaic",
                "ihv:processing_metadata": {"tool": "opendronemap"},
                "ihv:source": "derived",
                "start_datetime": "2026-02-08T00:00:00Z",
            },
        },
    ]
    script = """
const fs = require("node:fs");
const vm = require("node:vm");
const context = { window: { addEventListener() {} } };
vm.createContext(context);
vm.runInContext(fs.readFileSync("map/frontend/app.js", "utf8"), context);
const features = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(features.map((feature) => ({
  name: context.formatDatasetName(feature),
  date: context.formatDate(feature),
}))));
"""

    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        cwd=ROOT,
        input=json.dumps(features),
        text=True,
        capture_output=True,
    )

    assert json.loads(result.stdout) == [
        {"name": "Pix4D - Orthomosaic - All", "date": "2026-06-01"},
        {"name": "ODM - Orthomosaic - Ca/Cb/Cc", "date": "2026-02-08"},
    ]


def test_frontend_groups_imagery_and_filters_it_with_a_date_timeline() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()

    assert 'rgb: "RGB"' in app
    assert 'multispectral: "Multispectral"' in app
    assert 'ndvi: "Vegetation indices"' in app
    assert "datasetDate(feature)" in app
    assert "dataset.date === state.selectedDate" in app
    assert 'id="timeline-slider"' in index
    assert 'id="timeline-dates"' in index
    assert 'id="timeline-all"' in index
    assert 'id="imagery-all"' in index
    assert 'id="imagery-none"' in index
    assert 'id="imagery-invert"' in index
    assert "function setAllDatasets(enabled)" in app
    assert "function bindDatasetSelectionActions()" in app
    assert "checkbox.dataset.datasetId = dataset.layerId" in app
    assert 'querySelectorAll("#dataset-list input")' in app
    assert "updateDatasetCount();" in app
    assert index.count('class="panel filter-panel"') == 2
    assert (
        ".filter-panel[open] > summary.panel-heading::before"
        in (ROOT / "map/frontend/styles.css").read_text()
    )


def test_frontend_persists_and_restores_map_ui_state_without_breaking_storage_restrictions() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()

    assert 'const UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v1";' in app
    assert "function loadPersistedUiState()" in app
    assert "function persistUiState()" in app
    assert "function restoreEnabledFeatures(items, key)" in app
    assert "function restoreFeatureOrder(items, key)" in app
    assert "function restoreDisclosureState(root = document)" in app
    assert 'state.map.on("moveend", persistUiState)' in app
    assert 'data-ui-state-key="panel:imagery"' in index
    assert 'data-ui-state-key="panel:reference"' in index
    assert 'data-ui-state-key="reference:boundaries"' in index
    assert 'data-ui-state-key="reference:sensors"' in index

    script = """
const fs = require("node:fs");
const vm = require("node:vm");
let savedValue = JSON.stringify({
  version: 1,
  enabledDatasetIds: ["dataset-b"],
  selectedDate: "2026-06-01",
  viewport: { center: [-122.81, 38.52], zoom: 14 },
});
let written = null;
const details = [{ dataset: { uiStateKey: "panel:imagery" }, open: false }];
const context = {
  window: {
    addEventListener() {},
    localStorage: {
      getItem() { return savedValue; },
      setItem(key, value) { written = { key, value: JSON.parse(value) }; },
    },
  },
  document: {
    querySelectorAll() { return details; },
    querySelector(selector) { return selector === "#sensors-toggle" ? { checked: false } : null; },
  },
};
vm.createContext(context);
vm.runInContext(fs.readFileSync("map/frontend/app.js", "utf8"), context);
const restoredItems = [
  { feature: { id: "dataset-a" }, enabled: true },
  { feature: { id: "dataset-b" }, enabled: true },
];
context.restoreEnabledFeatures(restoredItems, "enabledDatasetIds");
const restoredViewport = context.savedViewport();
vm.runInContext(`
  state.map = {
    getCenter() { return { lng: -122.8, lat: 38.5 }; },
    getZoom() { return 13; },
  };
  state.loaded = { boundaries: true, datasets: true, sensors: true };
  state.datasets = [{ feature: { id: "dataset-a" }, enabled: true }];
  state.boundaries = [{ feature: { id: "boundary-a" }, enabled: false }];
  state.sensors = [{ feature: { id: "sensor-a" }, enabled: true }];
  state.selectedDate = "2026-07-15";
`, context);
context.persistUiState();
console.log(JSON.stringify({
  restoredEnabled: restoredItems.map((item) => item.enabled),
  restoredViewport,
  written,
}));
"""

    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    checks = json.loads(result.stdout)

    assert checks["restoredEnabled"] == [False, True]
    assert checks["restoredViewport"] == {
        "center": [-122.81, 38.52],
        "zoom": 14,
    }
    assert checks["written"] == {
        "key": "ihv-map-ui-state-v1",
        "value": {
            "disclosures": {"panel:imagery": False},
            "enabledBoundaryIds": [],
            "enabledDatasetIds": ["dataset-a"],
            "enabledSensorIds": ["sensor-a"],
            "orderedDatasetIds": ["dataset-a"],
            "selectedDate": "2026-07-15",
            "sensorsVisible": False,
            "version": 1,
            "viewport": {"center": [-122.8, 38.5], "zoom": 13},
        },
    }


def test_frontend_drag_stack_reorders_rasters_below_reference_layers() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    styles = (ROOT / "map/frontend/styles.css").read_text()

    assert "function updateDatasetRenderOrder()" in app
    assert "function reorderedDatasetItems(datasets, draggedLayerId, targetLayerId, placeAfter)" in app
    assert "card.draggable = true" in app
    assert 'heading.textContent = "Layer stack · top renders on top"' in app
    assert "state.map.moveLayer(dataset.layerId, beforeLayerId)" in app
    assert ".dataset-order-card" in styles
    assert ".dataset-order-card.is-drop-target" in styles

    script = """
const fs = require("node:fs");
const vm = require("node:vm");
const context = { window: { addEventListener() {} } };
vm.createContext(context);
vm.runInContext(fs.readFileSync("map/frontend/app.js", "utf8"), context);
const source = [
  { layerId: "top" },
  { layerId: "middle" },
  { layerId: "bottom" },
];
const reordered = context.reorderedDatasetItems(source, "bottom", "top", false);
const moves = [];
context.moves = moves;
vm.runInContext(`
  state.datasets = [
    { layerId: "top" },
    { layerId: "middle" },
    { layerId: "bottom" },
  ];
  state.map = {
    getLayer(id) {
      return ["top", "middle", "bottom", "ihv-boundary-fill"].includes(id) ? {} : undefined;
    },
    moveLayer(id, before) { moves.push([id, before || null]); },
  };
  updateDatasetRenderOrder();
`, context);
console.log(JSON.stringify({ reordered: reordered.map((item) => item.layerId), moves }));
"""

    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    checks = json.loads(result.stdout)

    assert checks["reordered"] == ["bottom", "top", "middle"]
    assert checks["moves"] == [
        ["bottom", "ihv-boundary-fill"],
        ["middle", "ihv-boundary-fill"],
        ["top", "ihv-boundary-fill"],
    ]


def test_boundary_geojson_matches_the_current_catalog_source() -> None:
    payload = json.loads((ROOT / "map/frontend/boundaries.geojson").read_text())

    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 44
    assert {feature["properties"]["boundary_name"] for feature in payload["features"]} >= {
        "B North",
        "H4",
        "P",
    }
    assert all(
        feature["geometry"]["type"] == "MultiPolygon" for feature in payload["features"]
    )
