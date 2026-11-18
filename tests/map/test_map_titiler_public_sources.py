"""Keep public raster requests within the project's anonymous S3 prefixes."""

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from map.tiler.public_sources import PublicRasterMiddleware


@pytest.fixture
def public_tiler() -> TestClient:
    """Use the real request guard before a reader-independent endpoint."""

    async def raster(request: Request) -> JSONResponse:
        return JSONResponse({"source": request.query_params["url"]})

    app = Starlette(routes=[Route("/cog/info", raster)])
    app.add_middleware(PublicRasterMiddleware)
    return TestClient(app)


@pytest.mark.parametrize(
    "source",
    [
        "s3://ihv-cenic/IHV/PUBLISHED/COG/example.tif",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/COG/example.tif",
        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/example.tif",
    ],
)
def test_anonymous_public_source_remains_readable(
    public_tiler: TestClient, source: str
) -> None:
    """Keep both advertised public prefixes available without a login."""
    response = public_tiler.get("/cog/info", params={"url": source})
    assert response.status_code == 200
    assert response.json()["source"].startswith("https://s3-west.nrp-nautilus.io/ihv-cenic/")


@pytest.mark.parametrize(
    "source",
    [
        "s3://ihv-cenic/_cvat/private.tif",
        "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/private.tif",
        "s3://other-bucket/IHV/public.tif",
        "https://example.org/ihv-cenic/IHV/public.tif",
        "http://s3-west.nrp-nautilus.io/ihv-cenic/IHV/public.tif",
        "https://s3-west.nrp-nautilus.io:444/ihv-cenic/IHV/public.tif",
        "https://user:password@s3-west.nrp-nautilus.io/ihv-cenic/IHV/public.tif",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/../_cvat/private.tif",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/%2e%2e/_cvat/private.tif",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/%252e%252e/_cvat/private.tif",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/a.tif?redirect=private",
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/a.tif#private",
        "/vsis3/ihv-cenic/_cvat/private.tif",
        "file:///var/run/secrets/kubernetes.io/serviceaccount/token",
        "/tmp/private.tif",
    ],
)
def test_private_and_untrusted_sources_never_reach_reader(
    public_tiler: TestClient, source: str
) -> None:
    """Reject private prefixes, alternate protocols, and URL interpretation tricks."""
    assert public_tiler.get("/cog/info", params={"url": source}).status_code == 403


def test_multiple_sources_are_rejected(public_tiler: TestClient) -> None:
    """Do not let repeated source parameters select a different upstream resource."""
    response = public_tiler.get(
        "/cog/info",
        params=[
            ("url", "s3://ihv-cenic/IHV/public.tif"),
            ("url", "s3://ihv-cenic/_cvat/private.tif"),
        ],
    )
    assert response.status_code == 403


@pytest.mark.parametrize("route", ["/stac/info", "/mosaicjson/info"])
def test_alternate_resource_readers_are_not_public(
    public_tiler: TestClient, route: str
) -> None:
    """Only the COG reader has the qualified public-source contract."""
    assert (
        public_tiler.get(route, params={"url": "https://example.org/private.json"}).status_code
        == 403
    )


def test_public_tiler_has_no_private_credentials() -> None:
    """A public raster must not acquire private reads through service credentials."""
    from pathlib import Path
    import yaml

    root = Path(__file__).resolve().parents[2]
    deployment = next(
        o
        for o in yaml.safe_load_all((root / "map/k8s/titiler.yaml").read_text())
        if o["kind"] == "Deployment"
    )
    pod = deployment["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    container = pod["containers"][0]
    assert not container.get("envFrom")
    assert not any("secretKeyRef" in e.get("valueFrom", {}) for e in container["env"])
    env = {e["name"]: e.get("value") for e in container["env"]}
    assert env["AWS_NO_SIGN_REQUEST"] == "YES"
