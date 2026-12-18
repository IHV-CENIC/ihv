"""Regression tests for the InfluxDB probe authentication and REST owners."""

from __future__ import annotations

from importlib.util import find_spec
import json
from pathlib import Path
from urllib.request import Request

import pytest

from sensors.influxdb.management import influxdb_api, influxdb_auth, influxdb_flux
from sensors.transport import http_transport
from sensors.transport.service_config import build_ssl_context
from tests.support.influxdb_management_support import request_context
from tests.support.http_response_support import FakeHTTPResponse


def test_influxdb_direct_owners_replace_the_common_facade() -> None:
    """Keep authentication, REST, and annotated Flux responsibilities independently owned."""

    assert find_spec("sensors.influxdb.influxdb_common") is None
    assert set(influxdb_auth.__all__) == {
        "INFLUXDB_CREDENTIALS_PATH",
        "InfluxRequestContext",
        "basic_auth_header",
        "build_auth_headers",
        "load_config",
        "load_request_context",
        "organization_query_params",
        "signin_session_headers",
        "token_request_context",
    }
    assert set(influxdb_api.__all__) == {
        "api_empty_request",
        "api_get_json",
        "api_json_request",
        "resolve_bucket_id",
    }
    assert set(influxdb_flux.__all__) == {
        "INFLUXDB_QUERY_PATHS",
        "api_flux_query",
        "measurement_names",
        "parse_annotated_csv_values",
        "query_path",
    }
    assert "api_json_request" not in influxdb_auth.__dict__
    assert "load_request_context" not in influxdb_api.__dict__
    assert "api_get_json" not in influxdb_flux.__dict__


def test_influxdb_json_request_owns_get_and_post_transport(monkeypatch) -> None:
    """Encode authenticated JSON POSTs on the same owner used by API GETs."""

    observed: dict[str, object] = {}

    def urlopen(request: Request, *, context: object = None) -> FakeHTTPResponse:
        observed.update(request=request, context=context)
        return FakeHTTPResponse(b'{"token": "created"}')

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    context = request_context()

    result = influxdb_api.api_json_request(
        context,
        "/api/v2/authorizations",
        method="POST",
        payload={"description": "collector"},
    )

    request = observed["request"]
    assert isinstance(request, Request)
    assert request.full_url == "https://influx.example.invalid/api/v2/authorizations"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Token fake"
    assert request.get_header("Accept") == "application/json"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data or b"") == {"description": "collector"}
    assert observed["context"] is None
    assert result == {"token": "created"}


def test_influxdb_empty_request_owns_authenticated_delete_transport(monkeypatch) -> None:
    """Keep empty authorization deletion on the shared authenticated request owner."""

    observed: dict[str, object] = {}

    def urlopen(request: Request, *, context: object = None) -> FakeHTTPResponse:
        observed.update(request=request, context=context)
        return FakeHTTPResponse(status=204)

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    context = request_context()

    status = influxdb_api.api_empty_request(
        context,
        "/api/v2/authorizations/auth-1",
        method="DELETE",
    )

    request = observed["request"]
    assert isinstance(request, Request)
    assert request.full_url.endswith("/api/v2/authorizations/auth-1")
    assert request.get_method() == "DELETE"
    assert request.get_header("Authorization") == "Token fake"
    assert observed["context"] is None
    assert status == 204


def test_influxdb_auth_helpers_share_one_contract(tmp_path: Path) -> None:
    """Keep the Influx inventory and variable probes on one shared auth/config contract."""
    config_path = tmp_path / "influx.yaml"
    config_path.write_text(
        "influxdb:\n"
        "  url: https://influx.example.invalid/api/v2\n"
        "  verify_tls: false\n"
        "  auth:\n"
        "    username: reader\n"
        "    password: secret\n"
        "    token_read: replace-with-token\n",
        encoding="utf-8",
    )

    inventory_config = influxdb_auth.load_config(config_path)
    variables_config = influxdb_auth.load_config(config_path)
    expected_auth_header = "Basic cmVhZGVyOnNlY3JldA=="

    assert inventory_config == variables_config
    assert influxdb_auth.basic_auth_header(inventory_config) == expected_auth_header
    assert influxdb_auth.basic_auth_header(variables_config) == expected_auth_header
    assert influxdb_auth.build_auth_headers(inventory_config) == (
        {"Authorization": expected_auth_header},
        "basic-bootstrap",
    )
    assert influxdb_auth.build_auth_headers(variables_config) == (
        {"Authorization": expected_auth_header},
        "basic-bootstrap",
    )
    assert build_ssl_context(inventory_config) is not None


def test_request_context_centralizes_token_setup(tmp_path: Path) -> None:
    """Build both probe contracts once from the canonical token-auth setup path."""
    config_path = tmp_path / "influx.yaml"
    config_path.write_text(
        "influxdb:\n"
        "  url: https://influx.example.invalid/api/v2\n"
        "  org_id: org-123\n"
        "  auth:\n"
        "    token_read: token-value\n",
        encoding="utf-8",
    )

    context = influxdb_auth.load_request_context(config_path)

    assert context.base_url == "https://influx.example.invalid"
    assert context.headers == {"Authorization": "Token token-value"}
    assert context.auth_mode == "token"
    assert influxdb_auth.organization_query_params(context.config) == {"orgID": "org-123"}


def test_token_request_context_uses_the_given_token_without_a_sign_in() -> None:
    """Build an admin or new-token context from the config URL and TLS setting only."""

    config = {"url": "https://influx.example.invalid/api/v2", "verify_tls": False}

    context = influxdb_auth.token_request_context(config, "admin", auth_mode="operator-token")

    assert context.base_url == "https://influx.example.invalid"
    assert context.headers == {"Authorization": "Token admin"}
    assert context.auth_mode == "operator-token"
    assert context.config is config
    assert context.ssl_context is not None
    with pytest.raises(ValueError, match="url is required"):
        influxdb_auth.token_request_context({}, "admin", auth_mode="operator-token")


def test_bucket_id_resolves_the_exact_bucket_on_the_server_filter(monkeypatch) -> None:
    """Filter by organization and name on the server, so one page always holds the bucket."""

    calls: list[str] = []
    monkeypatch.setattr(
        influxdb_api,
        "api_get_json",
        lambda _context, path: (
            calls.append(path) or {"buckets": [{"name": "ihv", "id": "bucket-1"}]}
        ),
    )

    assert (
        influxdb_api.resolve_bucket_id(request_context(), org_id="org-1", bucket_name="ihv")
        == "bucket-1"
    )
    assert calls == ["/api/v2/buckets?orgID=org-1&name=ihv"]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({}, "returned no bucket list"),
        ({"buckets": [{"name": "ihv-test", "id": "bucket-2"}]}, "found 0"),
        ({"buckets": [{"name": "ihv"}, {"name": "ihv"}]}, "found 2"),
        ({"buckets": [{"name": "ihv", "id": ""}]}, "has no ID"),
    ],
)
def test_bucket_id_refuses_an_unclear_answer(
    monkeypatch, payload: dict[str, object], message: str
) -> None:
    """Resolve no bucket from a malformed, foreign, duplicated, or ID-less answer."""

    monkeypatch.setattr(influxdb_api, "api_get_json", lambda *_: payload)

    with pytest.raises(ValueError, match=message):
        influxdb_api.resolve_bucket_id(request_context(), org_id="org-1", bucket_name="ihv")


def test_request_context_centralizes_basic_session_bootstrap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exchange Basic credentials once before either probe starts issuing API requests."""
    config_path = tmp_path / "influx.yaml"
    config_path.write_text(
        "influxdb:\n"
        "  url: https://influx.example.invalid\n"
        "  org: IHV\n"
        "  auth:\n"
        "    username: reader\n"
        "    password: secret\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        influxdb_auth,
        "signin_session_headers",
        lambda **_: ({"Cookie": "sid=abc"}, "session"),
    )

    context = influxdb_auth.load_request_context(config_path)

    assert context.headers == {"Cookie": "sid=abc"}
    assert context.auth_mode == "session"
