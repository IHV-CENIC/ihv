"""Regression coverage for the static React/MapLibre map frontend."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import yaml

from map.ingestion.sensors import sensor_records_from_csv


ROOT = Path(__file__).parents[1]


def _yaml_documents(path: str) -> list[dict]:
    return [doc for doc in yaml.safe_load_all((ROOT / path).read_text()) if doc]


def test_local_map_stack_serves_the_vite_build_with_the_existing_catalog_services() -> None:
    compose = yaml.safe_load((ROOT / "map/docker-compose.yml").read_text())
    services = compose["services"]

    assert services["titiler"]["image"] == "ghcr.io/developmentseed/titiler:2.0.5"
    assert services["frontend"]["ports"] == ["127.0.0.1:4173:8080"]
    assert "./frontend/dist:/usr/share/nginx/html:ro" in services["frontend"]["volumes"]
    assert (
        "./frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro"
        in services["frontend"]["volumes"]
    )
    assert services["frontend"]["image"] == "nginxinc/nginx-unprivileged:1.27-alpine"
    assert "stac-api" in services["frontend"]["depends_on"]
    assert "titiler" in services["frontend"]["depends_on"]


def test_titiler_manifest_keeps_the_internal_service_and_optional_s3_credentials() -> None:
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
    assert container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }


def test_frontend_manifest_uses_an_immutable_image_and_proxies_one_origin() -> None:
    documents = _yaml_documents("map/k8s/map-frontend.yaml")
    deployment = next(doc for doc in documents if doc["kind"] == "Deployment")
    ingress = next(doc for doc in documents if doc["kind"] == "Ingress")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    pod_spec = deployment["spec"]["template"]["spec"]
    nginx_conf = (ROOT / "map/frontend/nginx.conf").read_text()

    assert container["image"] == "__MAP_FRONTEND_IMAGE__"
    assert container["imagePullPolicy"] == "IfNotPresent"
    assert "volumes" not in pod_spec
    assert pod_spec["imagePullSecrets"] == [{"name": "gitlab-registry-push"}]
    assert "proxy_pass http://map-stac-api:8080/;" in nginx_conf
    assert "proxy_pass http://map-titiler:8000/;" in nginx_conf
    assert "proxy_pass http://map-better-auth:3000/api/auth/;" in nginx_conf
    assert "proxy_pass http://map-field-capture-api:8080/;" in nginx_conf
    assert nginx_conf.count('proxy_set_header Cookie "";') == 3
    assert "location = / {" in nginx_conf
    assert 'add_header Cache-Control "no-cache";' in nginx_conf
    assert ingress["spec"]["rules"][0]["host"] == "map-ihv-cenic.nrp-nautilus.io"
    assert container["securityContext"]["runAsNonRoot"] is True


def test_field_workspace_uses_same_origin_auth_without_coupling_public_map_requests() -> None:
    """A missing or stale auth cookie affects only the private route, not map loading."""

    entrypoint = (ROOT / "map/frontend/src/main.tsx").read_text()
    workspace = (ROOT / "map/frontend/src/FieldCaptureWorkspace.tsx").read_text()
    submission = (
        ROOT / "map/frontend/src/components/FieldCaptureSubmissionForm.tsx"
    ).read_text()
    coordinate_picker = (
        ROOT / "map/frontend/src/components/GpsCoordinatePicker.tsx"
    ).read_text()
    field_capture_api = (ROOT / "map/frontend/src/fieldCaptureApi.ts").read_text()
    scout_controls = (ROOT / "map/frontend/src/components/ScoutModeControls.tsx").read_text()
    scout_mode = (ROOT / "map/frontend/src/hooks/useScoutMode.ts").read_text()
    scout_records = (ROOT / "map/frontend/src/components/ScoutRecordsPanel.tsx").read_text()
    scout_route = (ROOT / "map/frontend/src/components/ScoutRouteContext.tsx").read_text()
    auth_client = (ROOT / "map/frontend/src/authClient.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    nginx_conf = (ROOT / "map/frontend/nginx.conf").read_text()

    assert 'window.location.pathname === "/field-capture"' in entrypoint
    assert 'fetch("/api/auth/token", { credentials: "include" })' in auth_client
    assert "createCaptureSession" in workspace
    assert "authClient.signIn.oauth2" in workspace
    assert "authClient.signUp.email" in workspace
    assert "authClient.signIn.email" in workspace
    assert "authClient.requestPasswordReset" in workspace
    assert "authClient.resetPassword" in workspace
    assert "Forgot password?" in workspace
    assert '"/field-capture?registration=pending"' in workspace
    assert 'get("registration") === "pending"' in workspace
    assert "EMAIL_VERIFICATION_PENDING_PATH" in workspace
    assert 'setAccountMode("verify-email")' in workspace
    assert "Confirm your email" in workspace
    assert "Check your inbox" in workspace
    assert "Create field account" in workspace
    assert "minLength={8}" in workspace
    assert 'credentials: "omit"' in catalog_requests
    assert "location /field-capture-api/" in nginx_conf
    assert 'proxy_set_header Cookie "";' in nginx_conf
    assert "FieldCaptureSubmissionForm" in workspace
    assert "Start a Scout session" in workspace
    assert 'document.body.classList.add("field-capture-page")' in workspace
    assert "Sign out" in workspace
    assert "navigator.geolocation.getCurrentPosition" in submission
    assert "GpsCoordinatePicker" in submission
    assert "onPositionChange={setPickedLocation}" in submission
    assert 'accept="image/*,audio/*,video/*"' in submission
    assert "createCaptureEvent" in submission
    assert "uploadCaptureMedia" in submission
    assert "captureSessionId?: string | null" in submission
    assert "Standalone field note" in submission
    assert "Save a note and attachments without starting" in submission
    assert '"/sessions"' in field_capture_api
    assert '"/events"' in field_capture_api
    assert '"/media/presign"' in field_capture_api
    assert "navigator.geolocation.watchPosition" in scout_mode
    assert "TRACK_POINT_INTERVAL_MS = 5_000" in scout_mode
    assert "appendTrackPoint" in scout_mode
    assert "navigator.mediaDevices.getUserMedia" in scout_mode
    assert "new MediaRecorder" in scout_mode
    assert "uploadCaptureMedia" in scout_mode
    assert 'source: "scout-mode"' in scout_mode
    assert "Start scout mode" in scout_controls
    assert "Record audio" in scout_controls
    assert "Record video" in scout_controls
    assert "media-src 'self' blob: https:" in (ROOT / "map/frontend/index.html").read_text()
    assert "ScoutRecordsPanel" in workspace
    assert "currentUserId={session.user.id}" in workspace
    assert "listScoutRecords" in scout_records
    assert "scoutMediaDownload" in scout_records
    assert "scoutRouteContext" in scout_records
    assert "Your records" in scout_records
    assert "ScoutRouteContext" in scout_route
    assert "Editable transcript" in submission
    assert 'new window.maplibregl.Marker({ draggable: !disabled })' in coordinate_picker
    assert "marker.on(\"dragend\"" in coordinate_picker
    assert 'map.on("click"' in coordinate_picker
    assert 'basemapStyle("street")' in coordinate_picker
    assert 'data: "/boundaries.geojson"' in coordinate_picker
    assert 'data: "/sensors.geojson"' in coordinate_picker
    assert "No catalog imagery is active here" in coordinate_picker


def test_react_vite_frontend_keeps_the_static_deployment_contract() -> None:
    package = json.loads((ROOT / "package.json").read_text())
    frontend_package = json.loads((ROOT / "map/frontend/package.json").read_text())
    components = json.loads((ROOT / "map/frontend/components.json").read_text())
    index = (ROOT / "map/frontend/index.html").read_text()
    config = (ROOT / "map/frontend/vite.config.ts").read_text()
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    timeline = (ROOT / "map/frontend/src/components/TimelineControl.tsx").read_text()
    controls = "\n".join(
        (ROOT / path).read_text()
        for path in (
            "map/frontend/src/components/ActiveLayerStack.tsx",
            "map/frontend/src/components/ImageryControls.tsx",
            "map/frontend/src/components/DatasetSelectionList.tsx",
            "map/frontend/src/components/BoundaryControls.tsx",
            "map/frontend/src/components/FeatureSelectionActions.tsx",
            "map/frontend/src/components/SensorControls.tsx",
        )
    )
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    entrypoint = (ROOT / "map/frontend/src/main.tsx").read_text()
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()

    assert {"better-auth", "react", "react-dom"} <= frontend_package["dependencies"].keys()
    assert "@mui/base" in frontend_package["dependencies"]
    assert {
        "vite",
        "typescript",
        "@vitejs/plugin-react",
        "maplibre-gl",
        "tailwindcss",
    } <= frontend_package["devDependencies"].keys()
    assert package["scripts"]["map:build"] == "npm --prefix map/frontend run build"
    assert package["scripts"]["map:dev"] == "npm --prefix map/frontend run dev --"
    assert components["style"] == "radix-nova"
    assert components["aliases"]["ui"] == "@/components/ui"
    assert 'createRoot(document.getElementById("root")!)' in entrypoint
    assert 'src="/src/main.tsx"' in index
    assert "https://unpkg.com/maplibre-gl@5.24.0/dist/maplibre-gl.js" in index
    assert index.index("maplibre-gl@5.24.0/dist/maplibre-gl.js") < index.index(
        'src="/src/main.tsx"'
    )
    assert 'assetsDir: "."' in config
    assert 'outDir: "dist"' in config
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    assert 'const STAC_SEARCH_URL = "/stac/search";' in public_sources
    assert 'const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";' in public_sources
    assert 'const SENSOR_GEOJSON_URL = "/sensors.geojson";' in public_sources
    assert "new maplibregl.Map" in runtime
    assert 'from "@/components/ui/accordion"' in controls
    assert 'from "@/components/ui/button"' in app
    assert 'from "@/components/ui/checkbox"' in controls
    assert 'from "@mui/base/Slider"' in timeline
    assert "TimelineControl" in app
    assert not (ROOT / "map/frontend/src/components/ui/slider.tsx").exists()
    assert "onValueChange" not in app
    assert "Array.isArray(value)" in timeline
    assert "value={Math.max(0, selectedIndex)}" in timeline
    assert "Show all dates" not in app
    assert "datasets.filter((dataset) => dataset.enabled)" in app
    assert "dates.includes(savedDate)" in app
    assert ".base-Slider-root" in (ROOT / "map/frontend/src/styles.css").read_text()
    assert 'from "@/components/ui/switch"' in controls
    assert "TooltipProvider" in entrypoint
    assert "<details" not in app
    assert "<input" not in app
    assert "persistUiState" in app
    assert "draggable" in controls
    assert "map.moveLayer(dataset.layerId, beforeLayerId)" in layer_sync
    assert "MAP_FRONTEND_IMAGE" in deploy
    assert "map/k8s/map-frontend.yaml" in deploy


def test_shadcn_accordion_content_can_grow_after_catalog_data_loads() -> None:
    accordion = (ROOT / "map/frontend/src/components/ui/accordion.tsx").read_text()

    assert 'data-slot="accordion-content"' in accordion
    assert "h-(--radix-accordion-content-height)" not in accordion


def test_react_frontend_uses_a_horizontal_control_bar_instead_of_a_sidebar() -> None:
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    panel = (ROOT / "map/frontend/src/components/MapControlPanel.tsx").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()

    assert '<header className="topbar">' in app
    assert 'aria-label="Map layer controls" className="topbar-menu"' in app
    assert 'className="topbar-footer"' not in app
    assert "Open STAC API" not in app
    assert "Open TiTiler" not in app
    assert '<aside className="sidebar"' not in app
    assert 'value={(disclosures[panelId] ?? false) ? panelId : ""}' in panel
    assert '"panel:imagery": panelId === "panel:imagery" ? expanded : false' in panel
    assert '"panel:boundaries": panelId === "panel:boundaries" ? expanded : false' in panel
    assert '"panel:sensors": panelId === "panel:sensors" ? expanded : false' in panel
    assert "panel:reference" not in panel
    assert "grid-template-rows: auto minmax(0, 1fr);" in styles
    assert "grid-template-columns: minmax(0, 1fr) auto;" in styles
    assert ".brand {\n  grid-column: 2;" in styles
    assert ".topbar-menu {\n  grid-column: 1;" in styles
    assert "@media (width <= 460px)" in styles
    assert ".topbar-menu .count" in styles
    assert '.topbar-menu > [data-slot="accordion"]' in styles
    assert "position: absolute;" in styles
    assert "position: fixed;" in styles


def test_topbar_labels_and_accordion_triggers_match_the_workspace_control() -> None:
    """Keep the public-map entry point and category controls visually and verbally aligned."""

    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    imagery = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()

    assert 'aria-label="Open Scout workspace"' in app
    assert "Workspace" in app
    assert "Field workspace" not in app
    assert '<span className="accordion-title">Imagery</span>' in imagery
    assert "Imagery layers" not in imagery
    assert ".workspace-link {" in styles
    assert ".topbar-menu .panel-heading {" in styles
    workspace_style = styles.split(".workspace-link {", maxsplit=1)[1].split("}", maxsplit=1)[
        0
    ]
    accordion_text_style = styles.split(".topbar-menu .panel-heading {", maxsplit=1)[1].split(
        "}", maxsplit=1
    )[0]
    assert "font-size: 0.8rem;" not in workspace_style
    assert "font-weight: 500;" not in workspace_style
    assert "color: #e9f7ec;" in accordion_text_style
    assert "font-size: 0.8rem;" in accordion_text_style
    assert "font-weight: 500;" in accordion_text_style


def test_react_frontend_retains_the_raster_catalog_and_titiler_contract() -> None:
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    catalog_datasets = (ROOT / "map/frontend/src/mapCatalogDatasets.ts").read_text()
    config = (ROOT / "map/frontend/src/mapConfig.ts").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()

    assert 'export const STAC_SEARCH_URL = "/stac/search";' in public_sources
    assert 'export const TITILER_URL = "/titiler";' in public_sources
    assert "Object.values(feature.assets || {}).find(assetIsRaster)" in catalog_datasets
    assert "/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?" in catalog_datasets
    assert 'ndvi: "(b3-b1)/(b3+b1)"' in catalog_datasets
    assert 'params.set("nodata", "0")' in catalog_datasets
    assert 'params.set("colormap_name", "rdylgn")' in catalog_datasets
    assert "catalogRasterSource" in layer_sync
    assert "catalogRasterLayer" in layer_sync
    assert "bounds: dataset.feature.bbox" in config
    assert "MAX_CATALOG_RASTER_ZOOM = 24" in config
    assert "maxzoom: MAX_CATALOG_RASTER_ZOOM" in config
    assert "maxZoom: MAX_CATALOG_RASTER_ZOOM" in runtime
    assert "MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS = 50" in catalog_datasets
    assert "isTinyOrthomosaicCog" in catalog_datasets
    assert "widthMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS" in catalog_datasets
    assert "heightMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS" in catalog_datasets
    assert "isTinyOrthomosaicCog(feature, asset)" in catalog_records
    assert "function catalogRasterSource" in config
    assert "function catalogRasterLayer" in config
    assert '"raster-opacity": 1' in config
    assert "dataset.enabled && (!selectedDate || dataset.date === selectedDate)" in layer_sync
    assert 'credentials: "omit"' in catalog_requests
    assert "Promise.allSettled" in catalog_requests
    assert "buildMapDatasets" in catalog_records
    assert (
        "connect-src 'self' https://tile.openstreetmap.org https://tile.opentopomap.org "
        "https://server.arcgisonline.com" in index
    )


def test_react_frontend_retains_boundary_and_sensor_map_behavior() -> None:
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    overlay = (ROOT / "map/frontend/src/components/MapOverlayCard.tsx").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()
    vegetation_scale = (
        ROOT / "map/frontend/src/hooks/useMapVegetationScaleControl.ts"
    ).read_text()
    boundary_geometry = (ROOT / "map/frontend/src/mapBoundaryGeometry.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    ugcs_labels = (ROOT / "map/frontend/src/mapUgcsLabels.ts").read_text()
    controls = (ROOT / "map/frontend/src/components/BoundaryControls.tsx").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()
    config = (ROOT / "map/frontend/src/mapConfig.ts").read_text()

    assert "displayBoundaryFeatures" in catalog_records
    assert "ugcsLabelFeatures" in layer_sync
    assert "getSource(BOUNDARY_SOURCE_ID)" in layer_sync
    assert "boundaryLayers" in layer_sync
    assert "sensorLayers" in layer_sync
    assert 'id: "ihv-boundary-fill"' in config
    assert 'id: "ihv-boundary-labels"' in config
    assert 'id: "ihv-sensor-points"' in config
    assert 'id: "ihv-sensor-labels"' in config
    assert "sensorLabelsVisibleAtScale" in layer_sync
    assert 'from "../mapBoundaryPresentation"' in catalog_records
    assert 'from "../mapBoundaryPresentation"' in controls
    assert 'from "../mapUgcsLabels"' in layer_sync
    assert "BOUNDARY_DISPLAY_NAMES" in presentation
    assert "geometryContainsPoint" in boundary_geometry
    assert "exteriorBoundaryLabelPoint" in ugcs_labels
    assert not (ROOT / "map/frontend/src/mapGeometry.ts").exists()
    assert '"text-offset": ["get", "display_text_offset"]' in config
    assert '"text-allow-overlap": true' in config
    assert '"fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID' in config
    assert '"text-font": ["Open Sans Italic", "Arial Unicode MS Regular"]' in config
    assert "as any" not in layer_sync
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
const presentation = await import(moduleUrl(withGeometry(
  fs.readFileSync("map/frontend/src/mapBoundaryPresentation.ts", "utf8"),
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

    assert output["bigLabelsOnOwnBoundary"] is True
    assert output["labelSets"][0] == output["labelSets"][1]


def test_frontend_release_builds_an_image_and_deploys_its_digest() -> None:
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()
    image_build = (ROOT / "map/scripts/build_frontend_image_in_k8s.sh").read_text()
    dockerfile = (ROOT / "map/k8s/Dockerfile.frontend").read_text()

    assert "FROM node:22-alpine AS build" in dockerfile
    assert "WORKDIR /workspace" in dockerfile
    assert "COPY map/frontend/package.json map/frontend/package-lock.json ./" in dockerfile
    assert "RUN npm ci" in dockerfile
    assert "COPY map/frontend/ /frontend-source/" in dockerfile
    assert "RUN cp -a /frontend-source/. /workspace/" in dockerfile
    assert "RUN npm run build" in dockerfile
    assert "FROM nginxinc/nginx-unprivileged:1.27-alpine" in dockerfile
    assert "map/frontend/nginx.conf /etc/nginx/conf.d/default.conf" in dockerfile
    assert "map/frontend/node_modules" in image_build
    assert "map/frontend/dist" in image_build
    assert "python3 -m scripts.dev.gitlab_registry_v2_probe" in image_build
    assert "REGISTRY_PROBE" not in image_build
    assert "gitlab_registry_v2_probe.py" not in image_build
    assert "length($3) == 71" in image_build
    assert "export MAP_FRONTEND_IMAGE=${immutable_image}" in image_build
    assert "MAP_FRONTEND_IMAGE must be an immutable image digest" in deploy
    assert "__MAP_FRONTEND_IMAGE__" in deploy
    assert "rollout restart deployment/map-frontend" not in deploy
    assert "create configmap map-frontend-static" not in deploy
    assert 'kubectl -n "$namespace" apply -f "$rendered_auth_manifest"' in deploy
    assert 'kubectl -n "$namespace" apply -f "$rendered_field_capture_manifest"' in deploy
    assert 'kubectl -n "$namespace" apply -f "$rendered_frontend_manifest"' in deploy
    assert "MAP_BETTER_AUTH_IMAGE must be an immutable image digest" in deploy
    assert "MAP_FIELD_CAPTURE_IMAGE must be an immutable image digest" in deploy
    assert deploy.index('apply -f "$rendered_field_capture_manifest"') < deploy.index(
        'apply -f "$rendered_frontend_manifest"'
    )


def test_react_frontend_keeps_persistence_and_drag_stack_contracts() -> None:
    """Protect persisted selection, direct control ownership, and raster draw ordering."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    catalog = (ROOT / "map/frontend/src/hooks/useMapCatalogData.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    active_layer_stack = (
        ROOT / "map/frontend/src/components/ActiveLayerStack.tsx"
    ).read_text()
    boundary_controls = (ROOT / "map/frontend/src/components/BoundaryControls.tsx").read_text()
    imagery_controls = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    dataset_selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    selection_actions = (
        ROOT / "map/frontend/src/components/FeatureSelectionActions.tsx"
    ).read_text()
    sensor_controls = (ROOT / "map/frontend/src/components/SensorControls.tsx").read_text()
    config = (ROOT / "map/frontend/src/mapConfig.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()
    state = (ROOT / "map/frontend/src/uiState.ts").read_text()
    catalog_datasets = (ROOT / "map/frontend/src/mapCatalogDatasets.ts").read_text()
    dataset_ordering = (ROOT / "map/frontend/src/mapDatasetOrdering.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()

    assert 'UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v2"' in state
    assert "loadPersistedUiState" in state
    assert "parsedUiState" in state
    assert "stringArray" in state
    assert "vegetationIndexRecord" in state
    assert "knownDatasetIds" in state
    assert "knownBoundaryIds" in state
    assert "knownSensorIds" in state
    assert "persistUiState" in state
    assert "restoreEnabledFeatures" in state
    assert "restoreDatasetOrder" in state
    assert "restoreVegetationIndices" in state
    assert "vegetationIndexByDatasetId" in state
    assert "overlayCardPositions" in state
    assert "basemap" in state
    assert "localStorage" in state
    assert "fetchMapCatalogSources" in catalog
    assert "Promise.allSettled" not in catalog
    assert 'credentials: "omit"' in catalog_requests
    assert "buildMapDatasets" in catalog_records
    assert "buildMapBoundaries" in catalog_records
    assert "buildMapSensors" in catalog_records
    assert "restoreVegetationIndices" in catalog_records
    assert "}, [initialUiState]);" in catalog
    assert "reorderedDatasetItems" in dataset_ordering
    assert "FeatureSelectionActions" in imagery_controls
    assert "ActiveLayerStack" not in imagery_controls
    assert "ActiveLayerStack" in app
    assert 'cardId="activeLayers"' in app
    assert (
        "const enabledDatasetCount = datasets.filter(({ enabled }) => enabled).length;" in app
    )
    assert "{enabledDatasetCount > 1 ? (" in app
    assert "DatasetSelectionList" in imagery_controls
    assert "ButtonGroup" not in imagery_controls
    assert "ButtonGroup" not in boundary_controls
    assert "ButtonGroup" not in sensor_controls
    assert "ButtonGroup" in selection_actions
    assert "onAll" in selection_actions
    assert "onNone" in selection_actions
    assert "onInvert" in selection_actions
    assert "draggable" in active_layer_stack
    assert "map.moveLayer(dataset.layerId, beforeLayerId)" in layer_sync
    assert "BASEMAPS" in app
    assert "map.setStyle(basemapStyle(basemap))" in runtime
    assert "setStyleRevision((revision) => revision + 1)" in runtime
    assert 'aria-label="Choose basemap"' in app
    assert "Street" in config
    assert "Topo" in config
    assert "Satellite" in config
    assert (
        "const activeDatasets = datasets.filter(({ enabled }) => enabled);"
        in active_layer_stack
    )
    assert "Active Layers · top renders on top" in active_layer_stack
    assert "if (!activeDatasets.length) return null;" in active_layer_stack
    assert "{activeDatasets.map((dataset) => (" in active_layer_stack
    assert "VEGETATION_INDEX_OPTIONS" in dataset_selection_list
    assert "Toggle ${label} imagery" in dataset_selection_list
    assert "groupChecked" in dataset_selection_list
    assert "updateGroupEnabled" in dataset_selection_list
    assert 'dataset.kind === "multispectral"' in dataset_selection_list
    assert 'className="dataset-index-select"' in dataset_selection_list
    assert 'ndre: "(b3-b4)/(b3+b4)"' in catalog_datasets
    assert 'gndvi: "(b3-b2)/(b3+b2)"' in catalog_datasets
    assert '"C High PG boundary": "Ca"' in presentation
    assert ".dataset-index-select" in styles
    assert ".layer-group-heading" in styles
    assert ".active-layers" in styles
    assert ".dataset-order-card.is-drop-target" in styles
    assert "body.field-capture-page" in styles
    assert ".gps-coordinate-picker-map" in styles


def test_react_frontend_can_group_and_sort_the_imagery_browser() -> None:
    """Keep grouping independent from persisted map draw order and layer selection."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    controls = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    browsing = (ROOT / "map/frontend/src/mapDatasetBrowsing.ts").read_text()
    catalog_datasets = (ROOT / "map/frontend/src/mapCatalogDatasets.ts").read_text()
    state = (ROOT / "map/frontend/src/uiState.ts").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()

    assert "imageryGrouping" in app
    assert "imagerySort" in app
    assert "imagerySortDirection" in app
    assert 'initialUiState.imageryGrouping || "type"' in app
    assert 'initialUiState.imagerySort || "date"' in app
    assert 'initialUiState.imagerySortDirection || "ascending"' in app
    assert 'aria-label="Group imagery layers"' in controls
    assert 'aria-label="Sort imagery layers"' in controls
    assert "data-sort-direction={sortDirection}" in controls
    assert "setSortDirection" in controls
    assert "DATASET_GROUPING_OPTIONS" in controls
    assert "DATASET_SORT_OPTIONS" in controls
    assert "browserDatasetGroups(datasets, grouping, sort, sortDirection)" in selection_list
    assert "updateGroupEnabled(" in selection_list
    assert "sortedDatasets" in browsing
    assert 'direction === "descending" ? -1 : 1' in browsing
    assert "compareBrowserGroups(left, right, grouping, direction)" in browsing
    assert 'value: "none"' in browsing
    assert 'value: "type"' in browsing
    assert 'value: "block"' in browsing
    assert 'value: "date"' in browsing
    assert "datasetBlock" in catalog_datasets
    assert "datasetGrouping(value.imageryGrouping)" in state
    assert "datasetSort(value.imagerySort)" in state
    assert "datasetSortDirection(value.imagerySortDirection)" in state
    assert ".imagery-selection-toolbar" in styles
    assert ".imagery-browse-control" in styles
    assert ".imagery-sort-control" in styles
    assert ".imagery-sort-direction" in styles


def test_react_frontend_supports_extended_indices_and_rgb_vari_rendering() -> None:
    """Protect index rendering and the legend-owned vegetation guide trigger."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    vegetation_scale = (
        ROOT / "map/frontend/src/hooks/useMapVegetationScaleControl.ts"
    ).read_text()
    catalog_datasets = (ROOT / "map/frontend/src/mapCatalogDatasets.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    index_help = (
        ROOT / "map/frontend/src/components/VegetationIndexHelpDialog.tsx"
    ).read_text()
    selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    active_layers = (ROOT / "map/frontend/src/components/ActiveLayerStack.tsx").read_text()
    state = (ROOT / "map/frontend/src/uiState.ts").read_text()
    styles = (ROOT / "map/frontend/src/styles.css").read_text()

    assert 'msavi: "MSAVI"' in catalog_datasets
    assert 'evi: "EVI"' in catalog_datasets
    assert 'ndwi: "NDWI"' in catalog_datasets
    assert 'msavi: "(2*b3+1-sqrt((2*b3+1)*(2*b3+1)-8*(b3-b1)))/2"' in catalog_datasets
    assert 'evi: "2.5*(b3-b1)/(b3+6*b1-7.5*b2+1)"' in catalog_datasets
    assert 'ndwi: "(b2-b3)/(b2+b3)"' in catalog_datasets
    assert 'const VARI_EXPRESSION = "(b2-b1)/(b2+b1-b3)"' in catalog_datasets
    assert "supportsRgbVari" in catalog_datasets
    assert "RGB_RENDERING_OPTIONS" in selection_list
    assert (
        "aria-label={`RGB rendering for ${formatDatasetName(dataset.feature)}`}"
        in selection_list
    )
    assert "updateDatasetRgbRendering" in selection_list
    assert "rgbRendering" in catalog_records
    assert "restoreRgbRenderings" in catalog_records
    assert "rgbRenderingByDatasetId" in state
    assert "restoreRgbRenderings" in state
    assert 'dataset.rgbRendering === "vari"' in active_layers
    assert "VegetationIndexHelpDialog" in app
    assert 'aria-label="Open vegetation index guide"' not in app
    assert 'setAttribute("aria-label", "Open vegetation index guide")' in vegetation_scale
    assert 'aria-controls", "vegetation-index-help"' in vegetation_scale
    assert 'this.helpButton.addEventListener("click", onOpenHelp)' in vegetation_scale
    assert "map-vegetation-scale-help-trigger" in vegetation_scale
    assert "VEGETATION_INDEX_HELP_ITEMS" in catalog_datasets
    assert "VARI" in catalog_datasets
    assert "<dialog" in index_help
    assert "showModal" in index_help
    assert "vegetation-index-help-trigger" not in styles
    assert "map-vegetation-scale-help-trigger" in styles
    assert "vegetation-index-help-dialog" in styles


def test_react_frontend_uses_focused_public_map_utility_owners() -> None:
    """Prevent the retired mixed utility module from returning as a frontend facade."""
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    catalog_datasets = (ROOT / "map/frontend/src/mapCatalogDatasets.ts").read_text()
    feature_state = (ROOT / "map/frontend/src/mapFeatureState.ts").read_text()
    sensor_presentation = (ROOT / "map/frontend/src/mapSensorPresentation.ts").read_text()
    dataset_ordering = (ROOT / "map/frontend/src/mapDatasetOrdering.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    ui_state = (ROOT / "map/frontend/src/uiState.ts").read_text()

    assert not (ROOT / "map/frontend/src/mapUtils.ts").exists()
    assert "STAC_SEARCH_URL" in public_sources
    assert "datasetKind" in catalog_datasets
    assert "featureStateId" in feature_state
    assert "sensorLabelsVisibleAtScale" in sensor_presentation
    assert "reorderedDatasetItems" in dataset_ordering
    assert 'from "../mapPublicSources"' in catalog_requests
    assert 'from "../mapCatalogDatasets"' in catalog_records
    assert 'from "../mapFeatureState"' in catalog_records
    assert 'from "../mapSensorPresentation"' in catalog_records
    assert 'from "../mapFeatureState"' in layer_sync
    assert 'from "../mapSensorPresentation"' in layer_sync
    assert 'from "./mapCatalogDatasets"' in ui_state
    assert 'from "./mapFeatureState"' in ui_state


def test_react_frontend_retains_boundary_and_sensor_assets() -> None:
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    layer_sync = (ROOT / "map/frontend/src/hooks/useMapLayerSync.ts").read_text()
    boundary_geometry = (ROOT / "map/frontend/src/mapBoundaryGeometry.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    ugcs_labels = (ROOT / "map/frontend/src/mapUgcsLabels.ts").read_text()
    payload = json.loads((ROOT / "map/frontend/public/boundaries.geojson").read_text())
    sensors = json.loads((ROOT / "map/frontend/public/sensors.geojson").read_text())

    assert "displayBoundaryFeatures" in catalog_records
    assert "ugcsLabelFeatures" in layer_sync
    assert "BOUNDARY_DISPLAY_NAMES" in presentation
    assert "geometryContainsPoint" in boundary_geometry
    assert "ugcsLabelFeatures" in ugcs_labels
    assert not (ROOT / "map/frontend/src/mapGeometry.ts").exists()
    assert "sensorLabelsVisibleAtScale" in layer_sync
    assert "ihv-sensor-labels" in layer_sync
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 44
    assert {feature["properties"]["boundary_name"] for feature in payload["features"]} >= {
        "B North",
        "H4",
        "P",
    }
    assert sensors["type"] == "FeatureCollection"
    assert len(sensors["features"]) == 40
    assert {feature["id"] for feature in sensors["features"]} == {
        record["sensor_id"] for record in sensor_records_from_csv()
    }
