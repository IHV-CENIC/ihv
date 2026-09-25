"""Regression coverage for public map catalog, boundary, and sensor rendering."""

from __future__ import annotations

import json
from pathlib import Path

from tests.map_frontend_support import read_stylesheet
import subprocess

import pytest

from ingestion.sensor_catalog import sensor_records_from_csv
from map.scripts import export_boundary_geojson, export_sensor_geojson
from map.scripts import frontend_geojson
from common.json_helpers import write_json


ROOT = Path(__file__).parents[1]


def test_static_geojson_exporters_share_collection_and_write_owners(tmp_path: Path) -> None:
    """Keep extent aggregation and canonical JSON persistence on direct shared owners."""

    first = {"type": "Feature", "id": "first"}
    second = {"type": "Feature", "id": "second"}
    payload = frontend_geojson.build_feature_collection(
        [
            (first, (-121.9, 38.4, -121.7, 38.6)),
            (second, (-122.1, 38.3, -121.8, 38.7)),
        ]
    )
    output = tmp_path / "nested" / "features.geojson"
    write_json(output, payload, create_parents=True, compact=True)

    assert payload == {
        "type": "FeatureCollection",
        "bbox": [-122.1, 38.3, -121.7, 38.7],
        "features": [first, second],
    }
    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.1,38.3,-121.7,38.7],'
        '"features":[{"type":"Feature","id":"first"},'
        '{"type":"Feature","id":"second"}]}\n'
    )
    for exporter in (export_boundary_geojson, export_sensor_geojson):
        assert not hasattr(exporter, "_collection")
        assert exporter.write_json is write_json
    assert not hasattr(frontend_geojson, "write_feature_collection")
    assert frontend_geojson.__all__ == ["build_feature_collection"]

    with pytest.raises(ValueError):
        frontend_geojson.build_feature_collection([])


def test_boundary_geojson_exporter_writes_compact_collection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the boundary command on the shared compact JSON writer contract."""
    output = tmp_path / "nested" / "boundaries.geojson"
    monkeypatch.setattr(
        export_boundary_geojson,
        "load_postgis_boundary_records",
        lambda: [
            {
                "boundary_id": "block-a",
                "boundary_name": "A",
                "boundary_type": "vineyard_block",
                "bbox": [-122.1, 38.3, -121.8, 38.7],
                "geometry": {"type": "Polygon", "coordinates": []},
            }
        ],
    )
    monkeypatch.setattr(
        "sys.argv",
        ["export_boundary_geojson", "--output", str(output)],
    )

    export_boundary_geojson.main()

    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.1,38.3,-121.8,38.7],'
        '"features":[{"type":"Feature","id":"block-a",'
        '"bbox":[-122.1,38.3,-121.8,38.7],"properties":{"boundary_id":"block-a",'
        '"boundary_name":"A","boundary_type":"vineyard_block"},'
        '"geometry":{"type":"Polygon","coordinates":[]}}]}\n'
    )
    assert capsys.readouterr().out == f"wrote 1 boundaries to {output}\n"


def test_sensor_geojson_exporter_writes_compact_collection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the sensor command on the shared compact JSON writer contract."""
    output = tmp_path / "nested" / "sensors.geojson"
    monkeypatch.setattr(
        export_sensor_geojson,
        "sensor_records_from_csv",
        lambda *_args, **_kwargs: [
            {
                "sensor_id": "sensor-1",
                "sensor_name": "Sensor 1",
                "block_id": "block-a",
                "label": "Sensor 1",
                "description": "Probe",
                "influx_device_id": None,
                "geometry": {"type": "Point", "coordinates": [-122.0, 38.5]},
            }
        ],
    )
    monkeypatch.setattr(
        "sys.argv",
        ["export_sensor_geojson", "--output", str(output)],
    )

    export_sensor_geojson.main()

    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.0,38.5,-122.0,38.5],'
        '"features":[{"type":"Feature","id":"sensor-1",'
        '"properties":{"sensor_id":"sensor-1","sensor_name":"Sensor 1",'
        '"block_id":"block-a","label":"Sensor 1","description":"Probe",'
        '"influx_device_id":null},"geometry":{"type":"Point",'
        '"coordinates":[-122.0,38.5]}}]}\n'
    )
    assert capsys.readouterr().out == f"wrote 1 sensors to {output}\n"


def test_react_frontend_retains_the_raster_catalog_and_titiler_contract() -> None:
    """Protect public STAC discovery and TiTiler raster construction."""
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    catalog_sync = (ROOT / "map/frontend/src/hooks/useMapCatalogLayerSync.ts").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    dataset_metadata = (ROOT / "map/frontend/src/mapDatasetMetadata.ts").read_text()
    raster_rendering = (ROOT / "map/frontend/src/mapRasterRendering.ts").read_text()
    catalog_raster = (ROOT / "map/frontend/src/mapCatalogRaster.ts").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()

    assert 'export const STAC_SEARCH_URL = "/stac/search";' in public_sources
    assert 'export const TITILER_URL = "/titiler";' in public_sources
    assert "feature.assets?.data" in dataset_metadata
    assert 'asset.roles?.includes("boundary-clip")' in dataset_metadata
    assert "datasetRasterViews(feature)" in catalog_records
    assert "/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?" in raster_rendering
    assert 'ndvi: "(b3-b1)/(b3+b1)"' in raster_rendering
    assert 'params.set("nodata", "0")' in raster_rendering
    assert 'params.set("colormap_name", "rdylgn")' in raster_rendering
    assert "catalogRasterSource" in catalog_sync
    assert "catalogRasterLayer" in catalog_sync
    assert "bounds: dataset.feature.bbox" in catalog_raster
    assert "MAX_CATALOG_RASTER_ZOOM = 24" in catalog_raster
    assert "maxzoom: MAX_CATALOG_RASTER_ZOOM" in catalog_raster
    assert "maxZoom: MAX_CATALOG_RASTER_ZOOM" in runtime
    assert "MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS = 50" in dataset_metadata
    assert "isTinyOrthomosaicCog" in dataset_metadata
    assert "widthMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS" in dataset_metadata
    assert "heightMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS" in dataset_metadata
    assert "isTinyOrthomosaicCog(feature, asset)" in catalog_records
    assert "function catalogRasterSource" in catalog_raster
    assert "function catalogRasterLayer" in catalog_raster
    assert '"raster-opacity": 1' in catalog_raster
    assert "dataset.enabled &&" in catalog_sync
    assert "isVisible(dataset.layerId)" in catalog_sync
    assert "(!selectedDate || dataset.date === selectedDate)" in catalog_sync
    assert '"raster-opacity", opacity(dataset.layerId) / 100' in catalog_sync
    assert 'credentials: "omit"' in catalog_requests
    assert "Promise.allSettled" in catalog_requests
    assert "buildMapDatasets" in catalog_records
    assert (
        "connect-src 'self' https://tile.openstreetmap.org https://tile.opentopomap.org "
        "https://server.arcgisonline.com" in index
    )


def test_react_frontend_retains_boundary_and_sensor_map_behavior() -> None:
    """Keep boundary, sensor, scale, and draggable-overlay ownership intact."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    reference_sync = (ROOT / "map/frontend/src/hooks/useMapReferenceLayerSync.ts").read_text()
    overlay = (ROOT / "map/frontend/src/components/MapOverlayCard.tsx").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()
    vegetation_scale = (
        ROOT / "map/frontend/src/hooks/useMapVegetationScaleControl.ts"
    ).read_text()
    boundary_geometry = (ROOT / "map/frontend/src/mapBoundaryGeometry.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    ugcs_labels = (ROOT / "map/frontend/src/mapUgcsLabels.ts").read_text()
    controls = (ROOT / "map/frontend/src/components/BoundaryControls.tsx").read_text()
    styles = read_stylesheet()
    reference_layers = (ROOT / "map/frontend/src/mapReferenceLayers.ts").read_text()

    assert "displayBoundaryFeatures" in catalog_records
    assert "ugcsLabelFeatures" in reference_sync
    assert "getSource(BOUNDARY_SOURCE_ID)" in reference_sync
    assert "boundaryLayers" in reference_sync
    assert "sensorLayers" in reference_sync
    assert 'id: "ihv-boundary-fill"' in reference_layers
    assert 'id: "ihv-boundary-labels"' in reference_layers
    assert 'id: "ihv-sensor-points"' in reference_layers
    assert 'id: "ihv-sensor-labels"' in reference_layers
    assert "sensorLabelsVisibleAtScale" in reference_sync
    assert 'from "../mapBoundaryPresentation"' in catalog_records
    assert 'from "../mapBoundaryPresentation"' in controls
    assert 'from "../mapUgcsLabels"' in reference_sync
    assert "BOUNDARY_DISPLAY_NAMES" in presentation
    assert "geometryContainsPoint" in boundary_geometry
    assert "exteriorBoundaryLabelPoint" in ugcs_labels
    assert not (ROOT / "map/frontend/src/mapGeometry.ts").exists()
    assert '"text-offset": ["get", "display_text_offset"]' in reference_layers
    assert '"text-allow-overlap": true' in reference_layers
    assert '"fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID' in reference_layers
    assert '"text-font": ["Open Sans Italic", "Arial Unicode MS Regular"]' in reference_layers
    assert "as any" not in reference_sync
    assert 'new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" })' in runtime
    assert "useMapVegetationScaleControl" in app
    assert "MapScaleLegend" not in app
    assert 'map.addControl(control, "bottom-left")' in vegetation_scale
    assert '"maplibregl-ctrl map-vegetation-scale-control"' in vegetation_scale
    assert "container.hidden = !visible" in vegetation_scale
    assert "map.hasControl(control)" in vegetation_scale
    assert 'from "@/components/ui/collapsible"' in overlay
    assert "<MapOverlayCard" in app
    assert "onPointerDown={startDragging}" in overlay
    assert "overlayCardPositions" in app
    assert "linear-gradient(" in styles
    assert ".maplibregl-ctrl-bottom-left .map-vegetation-scale-control" in styles
    assert "clear: none;" in styles
    assert ".map-scale-legend" not in styles


def test_ugcs_label_anchors_stay_with_their_own_boundaries_across_zoom_levels() -> None:
    """Verify generated UGCS labels remain on their source boundary geometry."""
    script = """
import fs from "node:fs";
const moduleUrl = (source) => "data:text/javascript," + encodeURIComponent(source);
const geometryUrl = moduleUrl(
  fs.readFileSync("map/frontend/src/mapBoundaryGeometry.ts", "utf8"),
);
const withGeometry = (source) => source.replace(
  'from "./mapBoundaryGeometry";',
  `from "${geometryUrl}";`,
);
const aliases = JSON.parse(fs.readFileSync("ingestion/boundary_aliases.json", "utf8"));
const presentation = await import(moduleUrl(withGeometry(
  fs.readFileSync("map/frontend/src/mapBoundaryPresentation.ts", "utf8").replace(
    'import boundaryAliases from "../../../ingestion/boundary_aliases.json";',
    `const boundaryAliases = ${JSON.stringify(aliases)};`,
  ),
)));
const labels = await import(moduleUrl(withGeometry(
  fs.readFileSync("map/frontend/src/mapUgcsLabels.ts", "utf8"),
)));
const features = presentation.displayBoundaryFeatures(
  JSON.parse(fs.readFileSync("map/frontend/public/boundaries.geojson", "utf8")).features,
);
const onBoundary = (point, feature) => {
  const polygons = feature.geometry.type === "Polygon"
    ? [feature.geometry.coordinates]
    : feature.geometry.coordinates;
  return polygons.some(([ring]) => ring.slice(1).some((current, index) => {
    const previous = ring[index];
    const cross = (point[0] - previous[0]) * (current[1] - previous[1])
      - (point[1] - previous[1]) * (current[0] - previous[0]);
    const dot = (point[0] - previous[0]) * (point[0] - current[0])
      + (point[1] - previous[1]) * (point[1] - current[1]);
    return Math.abs(cross) < 1e-10 && dot <= 1e-12;
  }));
};
const labelSets = [
  { bounds: [-122.92, 38.44, -122.88, 38.47] },
  { bounds: [-122.903, 38.452, -122.893, 38.46] },
].map(() => labels.ugcsLabelFeatures(features, features));
console.log(JSON.stringify({
  labelSets,
  displayNames: features.map((feature) => feature.properties.display_name),
  bigLabelsOnOwnBoundary: labelSets[0]
    .filter((label) => label.properties.display_name.startsWith("Big "))
    .every((label) => onBoundary(label.geometry.coordinates, features.find(
      (feature) => `${feature.id}-label` === label.id,
    ))),
}));
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        cwd=ROOT,
        text=True,
    )
    output = json.loads(result.stdout)

    assert {"Big 1", "Big 2", "Big 3", "Big 4", "Ca-Cc", "B North"} <= set(
        output["displayNames"]
    )
    assert "Big-1" not in output["displayNames"]
    assert output["bigLabelsOnOwnBoundary"] is True
    assert output["labelSets"][0] == output["labelSets"][1]


def test_react_frontend_uses_focused_public_map_utility_owners() -> None:
    """Prevent the retired mixed utility module from returning as a frontend facade."""
    basemap = (ROOT / "map/frontend/src/mapBasemap.ts").read_text()
    catalog_raster = (ROOT / "map/frontend/src/mapCatalogRaster.ts").read_text()
    feature_sources = (ROOT / "map/frontend/src/mapFeatureSources.ts").read_text()
    reference_layers = (ROOT / "map/frontend/src/mapReferenceLayers.ts").read_text()
    scout_layers = (ROOT / "map/frontend/src/mapScoutLayers.ts").read_text()
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    dataset_metadata = (ROOT / "map/frontend/src/mapDatasetMetadata.ts").read_text()
    raster_rendering = (ROOT / "map/frontend/src/mapRasterRendering.ts").read_text()
    feature_state = (ROOT / "map/frontend/src/mapFeatureState.ts").read_text()
    sensor_presentation = (ROOT / "map/frontend/src/mapSensorPresentation.ts").read_text()
    dataset_ordering = (ROOT / "map/frontend/src/mapDatasetOrdering.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    dataset_browsing = (ROOT / "map/frontend/src/mapDatasetBrowsing.ts").read_text()
    dataset_controls = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    index_help = (
        ROOT / "map/frontend/src/components/VegetationIndexHelpDialog.tsx"
    ).read_text()
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    catalog_sync = (ROOT / "map/frontend/src/hooks/useMapCatalogLayerSync.ts").read_text()
    reference_sync = (ROOT / "map/frontend/src/hooks/useMapReferenceLayerSync.ts").read_text()
    initial_fit = (ROOT / "map/frontend/src/hooks/useInitialMapFit.ts").read_text()
    ui_state_schema = (ROOT / "map/frontend/src/uiStateSchema.ts").read_text()
    ui_state_snapshot = (ROOT / "map/frontend/src/uiStateSnapshot.ts").read_text()

    assert not (ROOT / "map/frontend/src/mapConfig.ts").exists()
    assert not (ROOT / "map/frontend/src/mapUtils.ts").exists()
    assert not (ROOT / "map/frontend/src/uiState.ts").exists()
    assert "basemapStyle" in basemap
    assert "catalogRasterSource" in catalog_raster
    assert "featureCollection" in feature_sources
    assert "boundaryLayers" in reference_layers
    assert "scoutPublicPointLayer" in scout_layers
    assert "STAC_SEARCH_URL" in public_sources
    assert not (ROOT / "map/frontend/src/mapCatalogDatasets.ts").exists()
    assert "datasetKind" in dataset_metadata
    assert "tileUrl" in raster_rendering
    assert "featureStateId" in feature_state
    assert "sensorLabelsVisibleAtScale" in sensor_presentation
    assert "reorderedDatasetItems" in dataset_ordering
    assert 'from "../mapPublicSources"' in catalog_requests
    assert 'from "../mapDatasetMetadata"' in catalog_records
    assert 'from "../mapRasterRendering"' in catalog_records
    assert 'from "./mapDatasetMetadata"' in dataset_browsing
    assert 'from "./mapRasterRendering"' in dataset_browsing
    assert 'from "../mapDatasetMetadata"' in dataset_controls
    assert 'from "../mapRasterRendering"' in dataset_controls
    assert 'from "../mapRasterRendering"' in index_help
    assert 'from "../mapFeatureState"' in catalog_records
    assert 'from "../mapSensorPresentation"' in catalog_records
    assert not (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").exists()
    assert 'from "./hooks/useMapCatalogLayerSync"' in app
    assert 'from "./hooks/useMapReferenceLayerSync"' in app
    assert 'from "./hooks/useInitialMapFit"' in app
    assert "useMapCatalogLayerSync({" in app
    assert "useMapReferenceLayerSync({" in app
    assert "useInitialMapFit({" in app
    assert 'from "../mapFeatureState"' in initial_fit
    assert 'from "../mapSensorPresentation"' in reference_sync
    assert 'from "../mapCatalogRaster"' in catalog_sync
    assert 'from "../mapFeatureSources"' in reference_sync
    assert 'from "../mapReferenceLayers"' in catalog_sync
    assert 'from "../mapReferenceLayers"' in reference_sync
    assert "map.addLayer(catalogRasterLayer(dataset), beforeLayerId)" in catalog_sync
    assert "map.fitBounds(" in initial_fit
    assert "fittedToData" in initial_fit
    assert "catalogRasterSource" not in reference_sync
    assert "catalogRasterSource" not in initial_fit
    assert "BOUNDARY_SOURCE_ID" not in catalog_sync
    assert "BOUNDARY_SOURCE_ID" not in initial_fit
    assert "featureBounds" not in catalog_sync
    assert "featureBounds" not in reference_sync
    assert all(
        "mapConfig" not in owner for owner in (catalog_sync, reference_sync, initial_fit)
    )
    assert catalog_sync.count("export ") == 1
    assert reference_sync.count("export ") == 1
    assert initial_fit.count("export ") == 1
    assert 'from "./mapDatasetMetadata"' in ui_state_schema
    assert 'from "./mapRasterRendering"' in ui_state_schema
    assert 'from "../uiState"' not in catalog_records
    assert 'from "./mapFeatureState"' in ui_state_snapshot


def test_react_frontend_retains_boundary_and_sensor_assets() -> None:
    """Keep checked-in boundary and sensor assets aligned with their direct owners."""
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    reference_sync = (ROOT / "map/frontend/src/hooks/useMapReferenceLayerSync.ts").read_text()
    boundary_geometry = (ROOT / "map/frontend/src/mapBoundaryGeometry.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    ugcs_labels = (ROOT / "map/frontend/src/mapUgcsLabels.ts").read_text()
    payload = json.loads((ROOT / "map/frontend/public/boundaries.geojson").read_text())
    sensors = json.loads((ROOT / "map/frontend/public/sensors.geojson").read_text())

    assert "displayBoundaryFeatures" in catalog_records
    assert "ugcsLabelFeatures" in reference_sync
    assert "BOUNDARY_DISPLAY_NAMES" in presentation
    assert "geometryContainsPoint" in boundary_geometry
    assert "ugcsLabelFeatures" in ugcs_labels
    assert not (ROOT / "map/frontend/src/mapGeometry.ts").exists()
    assert "sensorLabelsVisibleAtScale" in reference_sync
    assert "ihv-sensor-labels" in reference_sync
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 44
    assert {feature["properties"]["boundary_name"] for feature in payload["features"]} >= {
        "B North",
        "H4",
        "P",
    }
    assert sensors["type"] == "FeatureCollection"
    assert len(sensors["features"]) == 41
    assert {feature["id"] for feature in sensors["features"]} == {
        record["sensor_id"] for record in sensor_records_from_csv()
    }


def test_catalog_follows_post_tokens_and_rejects_pagination_cycles() -> None:
    """Later raster pages remain visible without following unproxied STAC links."""
    script = r"""
import fs from "node:fs";
import assert from "node:assert/strict";
import { stripTypeScriptTypes } from "node:module";
let source = fs.readFileSync("map/frontend/src/catalog/mapCatalogRequests.ts", "utf8");
source = source.replace(/import\s*\{[\s\S]*?\}\s*from "\.\.\/mapPublicSources";/,
  'const STAC_SEARCH_URL="/stac/search", ' +
  'BOUNDARY_GEOJSON_URL="/boundaries", SENSOR_GEOJSON_URL="/sensors";');
const moduleUrl = "data:text/javascript," + encodeURIComponent(stripTypeScriptTypes(source));
const {fetchMapCatalogSources} = await import(moduleUrl);
let cycle = false;
const requests = [];
globalThis.fetch = async (url, options) => {
  requests.push({url, options});
  if (url !== "/stac/search") return {ok:true, json:async()=>({features:[]})};
  const body = JSON.parse(options.body);
  return {ok:true, json:async()=>({
    features: [{id:body.token ? "later-raster" : "first-raster"}],
    links: body.token && !cycle ? [] : [{rel:"next", href:"http://wrong-host/search",
      method:"POST", body:{token:"page-two"}}]})};
};
const result = await fetchMapCatalogSources();
assert.deepEqual(result.datasets.value.features.map(f=>f.id),
  ["first-raster", "later-raster"]);
assert(requests.every(r=>r.options.credentials === "omit"));
assert(requests.every(r=>r.url.startsWith("/")));
cycle=true;
const failed = await fetchMapCatalogSources();
assert.equal(failed.datasets.status,"rejected");
assert.equal(failed.boundaries.status,"fulfilled");
assert.equal(failed.sensors.status,"fulfilled");
"""
    subprocess.run(
        ["node", "--disable-warning=ExperimentalWarning", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def test_imagery_boundary_aliases_share_one_display_group() -> None:
    """Catalog aliases must collapse to one imagery group while preserving route labels."""
    script = r"""
import fs from "node:fs";
import assert from "node:assert/strict";
import { stripTypeScriptTypes } from "node:module";
let source = fs.readFileSync("map/frontend/src/mapDatasetMetadata.ts", "utf8");
source = source.replace(/import boundaryAliases from .*?;/,
  `const boundaryAliases = ${fs.readFileSync("ingestion/boundary_aliases.json", "utf8")};`);
source = source.replace(/import type .*?;/gs, "");
const encoded = Buffer.from(stripTypeScriptTypes(source)).toString("base64");
const module = await import("data:text/javascript;base64," + encoded);
const feature = (value) => ({properties: {"ihv:block_id": value}});
const labels = ["B North", "B-North", "b north"]
  .map((value) => module.datasetBoundaryLabel(feature(value)));
assert.deepEqual(new Set(labels), new Set(["B North"]));
assert.equal(module.datasetBoundaryLabel(feature("Big-2")), "UgCS - Big 2");
const route = {properties: {"ihv:route_boundary_id": "C High PG boundary"}};
assert.equal(module.datasetBoundaryLabel(route), "UgCS - Ca-Cc");
const association = (id, status = "approved") => ({
  boundary_id: id, boundary_type: "ugcs_route_boundary", association_status: status,
});
const published = {properties: {"ihv:source_metadata": {coverage_evidence: {
  associations: [association("Big 4/Still boundary"), association("Big 3/Still boundary"),
    association("Big-4"), association("Big 1/Still boundary", "proposed")],
}}}};
assert.equal(module.datasetBoundaryLabel(published), "UgCS - Big 3 + UgCS - Big 4");
assert.equal(module.datasetBlock(published), "Big 3 + Big 4");
assert.equal(module.datasetBoundaryLabel({properties: {"ihv:source_metadata": {
  coverage_evidence: {associations: [association("C High PG boundary")]},
}}}), "UgCS - Ca-Cc");
assert.equal(module.datasetBoundaryLabel({properties: {"ihv:source_metadata": {
  coverage_evidence: {associations: [association("Big-1", "proposed")]},
}}}), "All");

"""
    subprocess.run(
        ["node", "--disable-warning=ExperimentalWarning", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def test_sensor_type_groups_ignore_locations_and_preserve_measurement_types() -> None:
    """Group catalog labels across blocks without conflating different sensor uses."""
    script = r"""
import fs from "node:fs";
import assert from "node:assert/strict";
import { stripTypeScriptTypes } from "node:module";
let source = fs.readFileSync("map/frontend/src/mapSensorPresentation.ts", "utf8");
source = source.replace(/import type .*?;/gs, "");
const module = await import("data:text/javascript;base64," +
  Buffer.from(stripTypeScriptTypes(source)).toString("base64"));
const feature = (properties) => ({properties});
assert.equal(module.sensorType(feature({label: "CO₂ Sensor - B North"})), "CO₂ Sensor");
assert.equal(module.sensorType(feature({label: "CO₂ Sensor - Office (Inside)"})),
  "CO₂ Sensor");
assert.equal(module.sensorType(feature({label: "Soil Sensor (Quad) - Ca Sensor 1"})),
  "Soil Sensor (Quad)");
assert.notEqual(module.sensorType(feature({label: "Soil Matric Sensor - F"})),
  module.sensorType(feature({label: "Weather Station - I"})));
assert.equal(module.sensorType(feature({sensor_type: "Weather station",
  label: "Local label"})),
  "Weather station");
assert.equal(module.sensorType(feature({description: "Pulse counter"})), "Pulse counter");
assert.equal(module.sensorType(feature({})), "Unknown type");
"""
    subprocess.run(
        ["node", "--disable-warning=ExperimentalWarning", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
