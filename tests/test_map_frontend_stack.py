"""Regression tests for the first MapLibre/TiTiler deployment slice."""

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
    assert "./frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro" in services["frontend"]["volumes"]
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
    assert deployment["spec"]["template"]["spec"]["volumes"][0]["configMap"]["name"] == "map-frontend-static"
    assert ingress["spec"]["rules"][0]["host"] == "map-ihv-cenic.nrp-nautilus.io"
    assert container["securityContext"]["runAsNonRoot"] is True


def test_frontend_discovers_http_rasters_and_builds_titiler_tiles() -> None:
    app = (ROOT / "map/frontend/app.js").read_text()
    index = (ROOT / "map/frontend/index.html").read_text()

    assert 'const STAC_SEARCH_URL = "/stac/search";' in app
    assert 'const TITILER_URL = "/titiler";' in app
    assert "Object.values(feature.assets || {}).find(assetIsRaster)" in app
    assert "/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?" in app
    assert "feature.bbox" in app
    assert "bounds: dataset.feature.bbox" in app
    assert "connect-src 'self' https://tile.openstreetmap.org" in index
