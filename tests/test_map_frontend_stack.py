"""Regression tests for the first MapLibre/TiTiler deployment slice."""

import json
from pathlib import Path

import yaml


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
    assert 'id="boundaries-invert"' in index
    assert 'id="boundaries-clear"' in index
    assert "getSource(BOUNDARY_SOURCE_ID)" in app
    assert ".setData(" in app
    assert "--from-file=boundaries.geojson=" in deploy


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
    assert index.count('class="panel filter-panel" open') == 2
    assert (
        ".filter-panel[open] > summary.panel-heading::before"
        in (ROOT / "map/frontend/styles.css").read_text()
    )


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
