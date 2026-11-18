"""Regression coverage for local and Kubernetes map frontend deployment."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from dev.checks.check_nginx_config import testable_nginx_config as nginx_test_config
from pathlib import Path

from tests.support.map_frontend_support import read_stylesheet

import yaml


ROOT = Path(__file__).parents[2]


def _yaml_documents(path: str) -> list[dict]:
    """Load all nonempty YAML documents from a repository-relative path."""
    return [doc for doc in yaml.safe_load_all((ROOT / path).read_text()) if doc]


def test_local_map_stack_serves_the_vite_build_with_the_existing_catalog_services() -> None:
    """Keep Compose wiring aligned with the static frontend and catalog services."""
    compose = yaml.safe_load((ROOT / "map/deployment/docker-compose.yml").read_text())
    services = compose["services"]

    assert services["titiler"]["image"] == "ghcr.io/developmentseed/titiler:2.2.1"
    assert services["frontend"]["ports"] == ["127.0.0.1:4173:8080"]
    assert "../frontend/dist:/usr/share/nginx/html:ro" in services["frontend"]["volumes"]
    assert (
        "../frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro"
        in services["frontend"]["volumes"]
    )
    assert services["frontend"]["image"] == (
        "nginxinc/nginx-unprivileged:1.30.4-alpine3.24@"
        "sha256:44e36330f74d4f3a1d4e222acca9e23b401fb87811a7597024502bb759c4dd49"
    )
    assert "stac-api" in services["frontend"]["depends_on"]
    assert "titiler" in services["frontend"]["depends_on"]


def test_titiler_manifest_keeps_the_internal_service_without_private_credentials() -> None:
    """Keep anonymous imagery access without a private credential or projected token."""
    documents = _yaml_documents("map/k8s/titiler.yaml")
    deployment = next(doc for doc in documents if doc["kind"] == "Deployment")
    service = next(doc for doc in documents if doc["kind"] == "Service")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    env = {item["name"]: item for item in container["env"]}

    assert container["image"] == "ghcr.io/developmentseed/titiler:2.2.1"
    assert service["metadata"]["name"] == "map-titiler"
    assert service["spec"]["ports"][0]["port"] == 8000
    assert env["AWS_NO_SIGN_REQUEST"]["value"] == "YES"
    assert not {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_S3_ENDPOINT"} & env.keys()
    assert "envFrom" not in container
    assert deployment["spec"]["template"]["spec"]["automountServiceAccountToken"] is False
    assert container["readinessProbe"]["httpGet"]["path"] == "/"
    assert container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }


def test_frontend_manifest_uses_an_immutable_image_and_proxies_one_origin() -> None:
    """Keep the public ingress on one immutable frontend and same-origin proxy."""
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
    assert nginx_conf.count('proxy_set_header Cookie "";') == 4
    assert "location = / {" in nginx_conf
    assert 'add_header Cache-Control "no-cache";' in nginx_conf
    assert ingress["spec"]["rules"][0]["host"] == "map-ihv-cenic.nrp-nautilus.io"
    assert container["securityContext"]["runAsNonRoot"] is True


def test_react_vite_frontend_keeps_the_static_deployment_contract() -> None:
    """Protect the checked-in Vite, dependency, static-build, and deploy wiring."""
    package = json.loads((ROOT / "package.json").read_text())
    frontend_package = json.loads((ROOT / "map/frontend/package.json").read_text())
    components = json.loads((ROOT / "map/frontend/components.json").read_text())
    index = (ROOT / "map/frontend/index.html").read_text()
    config = (ROOT / "map/frontend/vite.config.ts").read_text()
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    app_state = (ROOT / "map/frontend/src/hooks/useMapAppState.ts").read_text()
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
    catalog_sync = (ROOT / "map/frontend/src/hooks/useMapCatalogLayerSync.ts").read_text()
    entrypoint = (ROOT / "map/frontend/src/main.tsx").read_text()
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()

    assert {"better-auth", "maplibre-gl", "react", "react-dom"} <= frontend_package[
        "dependencies"
    ].keys()
    assert "@mui/base" not in frontend_package["dependencies"]
    assert {
        "vite",
        "typescript",
        "@vitejs/plugin-react",
        "tailwindcss",
    } <= frontend_package["devDependencies"].keys()
    assert package["scripts"]["map:build"] == "npm --prefix map/frontend run build"
    assert package["scripts"]["map:dev"] == "npm --prefix map/frontend run dev --"
    assert components["style"] == "radix-nova"
    assert components["aliases"]["ui"] == "@/components/ui"
    assert 'createRoot(document.getElementById("root")!)' in entrypoint
    assert 'src="/src/main.tsx"' in index
    assert "unpkg.com" not in index
    assert "worker-src 'self' blob:" in index
    assert 'import "maplibre-gl/dist/maplibre-gl.css"' in entrypoint
    assert 'maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs")' in entrypoint
    assert 'import * as maplibregl from "maplibre-gl"' in runtime
    assert 'assetsDir: "."' in config
    assert "MAX_JAVASCRIPT_BYTES = 500_000" in config
    assert "mapLibreWorkerAssets()" in config
    assert 'command === "build"' in config
    assert "./node_modules/maplibre-gl/src/index.ts" in config
    assert "removeClassFieldsWithoutInitializer: true" in config
    assert "rolldownOptions" in config
    assert "rollupOptions" not in config
    assert "strictExecutionOrder: true" in config
    assert "chunkSizeWarningLimit" not in config
    assert 'outDir: "dist"' in config
    public_sources = (ROOT / "map/frontend/src/mapPublicSources.ts").read_text()
    assert 'const STAC_SEARCH_URL = "/stac/search";' in public_sources
    assert 'const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";' in public_sources
    assert 'const SENSOR_GEOJSON_URL = "/sensors.geojson";' in public_sources
    assert "new maplibregl.Map" in runtime
    assert 'from "@/components/ui/accordion"' in controls
    assert 'from "@/components/ui/button"' in app
    assert 'from "@/components/ui/checkbox"' in controls
    assert 'type="range"' in timeline
    assert 'aria-label="Select imagery date"' in timeline
    assert "Number(event.currentTarget.value)" in timeline
    assert "TimelineControl" in app
    assert not (ROOT / "map/frontend/src/components/ui/slider.tsx").exists()
    assert "onValueChange" not in app
    assert "const value = Math.max(0, selectedIndex)" in timeline
    assert "Show all dates" not in app
    assert "datasets.filter((dataset) => dataset.enabled)" in app_state
    assert "dates.includes(savedDate)" in app_state
    assert ".timeline-slider-input::-webkit-slider-thumb" in read_stylesheet()
    assert 'from "@/components/ui/switch"' in controls
    assert "TooltipProvider" in entrypoint
    assert "<details" not in app
    assert "<input" not in app
    assert "persistUiState" in app_state
    assert "draggable" in controls
    assert "map.moveLayer(dataset.layerId, beforeLayerId)" in catalog_sync
    assert "MAP_FRONTEND_IMAGE" in deploy
    assert "map/k8s/map-frontend.yaml" in deploy


def test_frontend_release_builds_an_image_and_deploys_its_digest() -> None:
    """Keep the image builder and stack deployer on immutable digest releases."""
    deploy = (ROOT / "map/scripts/deploy_map_stack.sh").read_text()
    image_build = (ROOT / "map/scripts/build_frontend_image_in_k8s.sh").read_text()
    dockerfile = (ROOT / "map/k8s/Dockerfile.frontend").read_text()

    assert (
        "FROM node:26.7.0-alpine3.24@"
        "sha256:aadf416b2cdce311a8811ba3f0608a61b77dbf997500e2eafe781b51f6a0b019 AS build"
        in dockerfile
    )
    assert "ARG NPM_VERSION=12.0.2" in dockerfile
    assert 'npm install --global "npm@${NPM_VERSION}"' in dockerfile
    assert "WORKDIR /workspace" in dockerfile
    assert "COPY map/frontend/package.json map/frontend/package-lock.json ./" in dockerfile
    assert "&& npm ci" in dockerfile
    assert "COPY map/frontend/ /frontend-source/" in dockerfile
    assert "RUN cp -a /frontend-source/. /workspace/" in dockerfile
    assert "RUN npm run build" in dockerfile
    assert (
        "FROM nginxinc/nginx-unprivileged:1.30.4-alpine3.24@"
        "sha256:44e36330f74d4f3a1d4e222acca9e23b401fb87811a7597024502bb759c4dd49" in dockerfile
    )
    assert "map/frontend/nginx.conf /etc/nginx/conf.d/default.conf" in dockerfile
    assert "map/frontend/node_modules" in image_build
    assert "map/frontend/dist" in image_build
    assert "k8s_image_registry_digest" in image_build
    assert "REGISTRY_PROBE" not in image_build
    assert "gitlab_registry_v2_probe.py" not in image_build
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


def test_html_revalidation_does_not_reuse_same_size_reproducible_build(tmp_path: Path) -> None:
    """Fixed timestamps must not validate HTML that points to an old bundle."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    html = tmp_path / "index.html"
    html.write_text("old bundle")
    os.utime(html, (0, 0))
    fragment = (ROOT / "map/frontend/nginx.conf").read_text()
    fragment = fragment.replace("listen 8080;", f"listen 127.0.0.1:{port};")
    fragment = fragment.replace("/usr/share/nginx/html", str(tmp_path))
    config = tmp_path / "nginx.conf"
    config.write_text(nginx_test_config(fragment, pid_path=tmp_path / "nginx.pid"))
    with subprocess.Popen(
        ["nginx", "-c", str(config), "-p", str(tmp_path), "-g", "daemon off;"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            url = f"http://127.0.0.1:{port}"
            for attempt in range(50):
                try:
                    with urlopen(url + "/healthz", timeout=1) as response:
                        assert response.status == 200
                    break
                except URLError:
                    if attempt == 49:
                        raise
                    time.sleep(0.02)
            html.write_text("new bundle")
            os.utime(html, (0, 0))
            for path in ("/", "/index.html", "/field-capture"):
                for headers in (
                    {"If-None-Match": '"0-a"'},
                    {"If-Modified-Since": "Thu, 01 Jan 1970 00:00:00 GMT"},
                ):
                    with urlopen(Request(url + path, headers=headers), timeout=2) as response:
                        assert response.status == 200
                        assert response.read() == b"new bundle"
                        assert response.headers.get("ETag") is None
        finally:
            process.terminate()
            process.wait(timeout=5)


def test_vite_development_styles_use_a_fresh_nonce_without_changing_build_policy() -> None:
    """Exercise Vite HTML transforms and keep the production policy unchanged."""
    script = r"""
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer, resolveConfig }
  from './map/frontend/node_modules/vite/dist/node/index.js';
const root = new URL('./map/frontend/', import.meta.url).pathname;
const source = await readFile(root + 'index.html', 'utf8');
const server = await createServer({root, server: {middlewareMode: true}});
try {
  const nonces = [];
  for (const path of ['/', '/field-capture']) {
    const html = await server.transformIndexHtml(path, source);
    const nonce = html.match(/property="csp-nonce" nonce="([^"]+)"/)?.[1];
    assert.ok(nonce, 'Vite styles need a nonce');
    assert.match(nonce, /^[A-Za-z0-9+/]{32}$/);
    assert.ok(html.includes(`style-src 'self' 'nonce-${nonce}';`));
    assert.ok(html.includes("script-src 'self';"));
    assert.ok(!html.includes("unsafe-inline"));
    nonces.push(nonce);
  }
  assert.notEqual(nonces[0], nonces[1]);
} finally {
  await server.close();
}
for (const mode of ['production', 'development']) {
  const build = await resolveConfig({root, mode}, 'build');
  assert.ok(!build.plugins.some(plugin => plugin.name === 'development-style-nonce'));
  assert.equal(build.html?.cspNonce, undefined);
}
assert.ok(source.includes("style-src 'self';"));
assert.ok(!source.includes('nonce-'));
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
