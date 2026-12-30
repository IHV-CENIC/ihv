"""HTTP-contract tests for the shared direct-model CVAT shim owner."""

from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from vision.cvat import cvat_shim_http
from vision.cvat import cvat_shim_routes
from vision.cvat.cvat_shim_contracts import (
    CvatDashboardVersionSettings,
    CvatInvocationBackend,
    CvatShimAppSettings,
)
from vision.serverless_gateway.app import create_app as create_gateway_app


class RecordingBackend:
    """Capture CVAT requests and optionally record an explicit preload request."""

    def __init__(self, response: Any) -> None:
        """Initialize an invocation response and empty request/preload history."""
        self.response = response
        self.payloads: list[Mapping[str, Any]] = []
        self.preload_calls = 0

    def invoke(self, payload: Mapping[str, Any]) -> Any:
        """Record one request and return the configured JSON-compatible result."""
        self.payloads.append(payload)
        return self.response

    def preload(self) -> None:
        """Record the shared startup hook's opt-in preload request."""
        self.preload_calls += 1


class FailingBackend:
    """Raise one controlled model error to exercise HTTP status translation."""

    def __init__(self, error: Exception) -> None:
        """Configure the error returned by every invocation."""
        self.error = error

    def invoke(self, payload: Mapping[str, Any]) -> Any:
        """Raise the configured error after accepting the parsed payload."""
        del payload
        raise self.error


def _settings() -> CvatShimAppSettings:
    """Build stable model-specific callbacks for the shared route contract."""

    def function_name() -> str:
        """Return the one function this isolated service advertises."""
        return "test-function"

    def function_document(name: str | None = None) -> dict[str, Any]:
        """Build a minimal CVAT discovery document for one requested function."""
        return {"metadata": {"name": name or function_name()}, "status": {"state": "ready"}}

    return CvatShimAppSettings(
        title="Test CVAT Shim",
        preload_environment="TEST_CVAT_LOAD_ON_STARTUP",
        logger_name="test_cvat_shim",
        failure_label="test model",
        function_name=function_name,
        function_document=function_document,
        dashboard_version=CvatDashboardVersionSettings(
            environment_prefix="TEST_CVAT_SHIM",
            default_label="test-shim",
        ),
    )


def _app(backend: CvatInvocationBackend):
    """Create an application using an injected test backend only."""
    return cvat_shim_http.create_cvat_shim_app(
        _settings(),
        backend_factory=lambda: backend,
        backend=backend,
    )


def test_cvat_http_factory_composes_direct_contract_and_route_owners() -> None:
    """Prevent compatibility exports from hiding the split CVAT shim owners."""

    assert cvat_shim_http.__all__ == ["create_cvat_shim_app"]
    assert not hasattr(cvat_shim_http, "CvatInvocationBackend")
    assert not hasattr(cvat_shim_http, "CvatShimAppSettings")
    assert cvat_shim_routes.__all__ == [
        "CvatRouteProvider",
        "register_cvat_api_routes",
    ]
    factory_source = Path(cvat_shim_http.__file__).read_text(encoding="utf-8")
    gateway_source = Path(create_gateway_app.__code__.co_filename).read_text(encoding="utf-8")
    assert "_routes.register_cvat_api_routes(" in factory_source
    assert "cvat_shim_routes.register_cvat_api_routes(" in gateway_source
    assert "@app.get" not in gateway_source
    assert "@app.post" not in gateway_source


def test_shared_routes_preserve_cvat_discovery_invocation_and_health_contract(
    monkeypatch: MonkeyPatch,
) -> None:
    """Expose one model's versions, discovery, targeted invocation, and readiness responses."""
    backend = RecordingBackend({"shapes": []})
    for suffix in ("ARCH", "GIT_COMMIT", "VERSION"):
        monkeypatch.delenv(f"TEST_CVAT_SHIM_{suffix}", raising=False)

    with TestClient(_app(backend)) as client:
        assert client.get("/api/versions").json() == {
            "dashboard": {
                "arch": "amd64",
                "gitCommit": "local",
                "label": "test-shim",
                "os": "linux",
            }
        }
        assert client.get("/api/functions").json() == {
            "test-function": {
                "metadata": {"name": "test-function"},
                "status": {"state": "ready"},
            }
        }
        assert client.get("/api/functions/test-function").status_code == 200
        assert client.get("/api/functions/other").status_code == 404
        assert client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "test-function"},
            json={"image": "first"},
        ).json() == {"shapes": []}
        assert client.post(
            "/api/function_invocations",
            headers={"x-nuclio-target": "test-function"},
            json={"image": "second"},
        ).json() == {"shapes": []}
        assert (
            client.post(
                "/api/function_invocations",
                headers={"x-nuclio-function-name": "other"},
                json={},
            ).status_code
            == 404
        )
        assert client.get("/healthz").json() == {"status": "ok"}

    assert backend.payloads == [{"image": "first"}, {"image": "second"}]


def test_shared_dashboard_versions_resolve_one_model_environment_family(
    monkeypatch: MonkeyPatch,
) -> None:
    """Resolve all model-owned build values through one typed shared version policy."""
    monkeypatch.setenv("TEST_CVAT_SHIM_ARCH", "arm64")
    monkeypatch.setenv("TEST_CVAT_SHIM_GIT_COMMIT", "deadbeef")
    monkeypatch.setenv("TEST_CVAT_SHIM_VERSION", "test-shim-v2")

    with TestClient(_app(RecordingBackend({}))) as client:
        assert client.get("/api/versions").json() == {
            "dashboard": {
                "arch": "arm64",
                "gitCommit": "deadbeef",
                "label": "test-shim-v2",
                "os": "linux",
            }
        }


def test_shared_route_translates_model_validation_and_availability_errors() -> None:
    """Keep CVAT's established 400 and 503 response behavior for backend failures."""
    with TestClient(_app(FailingBackend(ValueError("invalid image")))) as client:
        validation = client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "test-function"},
            json={},
        )
    assert validation.status_code == 400
    assert validation.json() == {"detail": "invalid image"}

    with TestClient(_app(FailingBackend(RuntimeError("model unavailable")))) as client:
        unavailable = client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "test-function"},
            json={},
        )
    assert unavailable.status_code == 503
    assert unavailable.json() == {"detail": "model unavailable"}


def test_gateway_reuses_shared_routes_with_live_discovery_and_target_precedence() -> None:
    """Preserve aggregate discovery, routing, status, and header policy on shared endpoints."""

    class RecordingUpstream:
        """Expose one discoverable function and record aggregate invocations."""

        def __init__(self, name: str, *, failure: str | None = None) -> None:
            """Configure one function identity and optional invocation failure."""

            self.name = name
            self.failure = failure
            self.discovery_calls = 0
            self.invocations: list[tuple[str, Any]] = []

        def functions(self) -> dict[str, dict[str, Any]]:
            """Return one ready function document and record the refresh."""

            self.discovery_calls += 1
            return {
                self.name: {
                    "metadata": {"name": self.name},
                    "status": {"state": "ready"},
                }
            }

        def invoke(self, function: str, payload: Any) -> Any:
            """Record one routed invocation or raise the configured outage."""

            self.invocations.append((function, payload))
            if self.failure is not None:
                raise RuntimeError(self.failure)
            return {"function": function, "payload": payload}

    primary = RecordingUpstream("primary-model")
    alternate = RecordingUpstream("alternate-model")
    with TestClient(create_gateway_app((primary, alternate))) as client:
        assert client.get("/api/versions").json() == {
            "dashboard": {
                "arch": "amd64",
                "label": "cvat-serverless-gateway",
                "os": "linux",
            }
        }
        assert list(client.get("/api/functions").json()) == [
            "primary-model",
            "alternate-model",
        ]
        assert client.get("/api/functions/alternate-model").status_code == 200
        assert client.get("/api/functions/missing").status_code == 404
        response = client.post(
            "/api/function_invocations",
            headers={
                "x-nuclio-function-name": "primary-model",
                "x-nuclio-target": "alternate-model",
            },
            json={"image": "preferred"},
        )
        assert response.json() == {
            "function": "primary-model",
            "payload": {"image": "preferred"},
        }
        assert (
            client.post(
                "/api/function_invocations",
                headers={"x-nuclio-target": "alternate-model"},
                json={"image": "alternate"},
            ).status_code
            == 200
        )
        assert client.post("/api/function_invocations", json={}).status_code == 404
        assert client.get("/healthz").json() == {"status": "ok"}

    assert primary.invocations == [("primary-model", {"image": "preferred"})]
    assert alternate.invocations == [("alternate-model", {"image": "alternate"})]
    assert primary.discovery_calls == alternate.discovery_calls == 6

    failing = RecordingUpstream("unavailable-model", failure="model service unavailable")
    with TestClient(create_gateway_app((failing,))) as client:
        unavailable = client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "unavailable-model"},
            json={},
        )
    assert unavailable.status_code == 503
    assert unavailable.json() == {"detail": "model service unavailable"}


def test_gateway_health_responds_during_slow_model_invocation() -> None:
    """An in-flight detector must not starve the gateway's Kubernetes probes."""

    class SlowUpstream:
        """Hold one model request while the gateway handles another request."""

        def __init__(self) -> None:
            self.entered = Event()
            self.release = Event()

        def functions(self) -> dict[str, dict[str, Any]]:
            return {"slow-model": {"metadata": {"name": "slow-model"}}}

        def invoke(self, function: str, payload: Any) -> Any:
            self.entered.set()
            if not self.release.wait(timeout=5):
                raise TimeoutError("test model was not released")
            return {"function": function, "payload": payload}

    upstream = SlowUpstream()
    with TestClient(create_gateway_app((upstream,))) as client:
        with ThreadPoolExecutor(max_workers=2) as pool:
            invocation = pool.submit(
                client.post,
                "/api/function_invocations",
                headers={"x-nuclio-function-name": "slow-model"},
                json={"image": "test"},
            )
            try:
                assert upstream.entered.wait(timeout=2)
                health = pool.submit(client.get, "/healthz")
                assert health.result(timeout=2).json() == {"status": "ok"}
            finally:
                upstream.release.set()
            assert invocation.result(timeout=2).json() == {
                "function": "slow-model",
                "payload": {"image": "test"},
            }


def test_model_specific_composition_keeps_each_public_title_and_function(
    monkeypatch: MonkeyPatch,
) -> None:
    """Keep the deployed SAM3 and YOLO26 factories as explicit shared-route compositions."""
    monkeypatch.setenv("SAM3_FUNCTION_NAME", "test-sam3")
    monkeypatch.setenv("YOLO26_MODEL_KIND", "semantic")
    monkeypatch.setenv("YOLO26_FUNCTION_NAME", "test-yolo26")

    from vision.sam3_shim.app import create_app as create_sam3_app
    from vision.yolo26_shim.app import create_app as create_yolo26_app

    sam3_backend = RecordingBackend({"shapes": []})
    yolo26_backend = RecordingBackend([])

    with TestClient(create_sam3_app(sam3_backend)) as client:
        assert client.app.title == "CVAT SAM3 Nuclio Shim"
        assert client.get("/api/functions/test-sam3").status_code == 200
        assert client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "test-sam3"},
            json={"image": "sam3"},
        ).json() == {"shapes": []}

    with TestClient(create_yolo26_app(yolo26_backend)) as client:
        assert client.app.title == "CVAT YOLO26 Detector Shim"
        assert client.get("/api/functions/test-yolo26").status_code == 200
        assert (
            client.post(
                "/api/function_invocations",
                headers={"x-nuclio-function-name": "test-yolo26"},
                json={"image": "yolo26"},
            ).json()
            == []
        )

    assert sam3_backend.payloads == [{"image": "sam3"}]
    assert yolo26_backend.payloads == [{"image": "yolo26"}]


def test_shared_startup_hook_only_preloads_when_the_model_opted_in(
    monkeypatch: MonkeyPatch,
) -> None:
    """Keep SAM3 and YOLO26's explicit startup-loading guard in the common owner."""
    backend = RecordingBackend([])
    monkeypatch.setenv("TEST_CVAT_LOAD_ON_STARTUP", "1")

    with TestClient(_app(backend)):
        pass

    assert backend.preload_calls == 1
