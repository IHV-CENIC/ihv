"""Regression tests for InfluxDB dashboard probe helpers."""

from __future__ import annotations

from importlib.util import find_spec
from io import BytesIO
import json
from pathlib import Path
from urllib.request import Request

import pytest

from dashboard.influxdb import (
    influxdb_api,
    influxdb_authorization_permissions,
    influxdb_auth,
    influxdb_bucket_inventory,
    influxdb_flux,
    influxdb_inventory,
    influxdb_inventory_summary,
    influxdb_variable_inventory,
    influxdb_variable_markdown,
    influxdb_variables,
    rotate_operator_read_token,
)
from dashboard.influxdb.operator_read_token import (
    AUTHORIZATION_DESCRIPTION,
    authorization_payload,
    config_with_read_token,
    matching_authorization_ids,
    write_private_config,
)
from scripts import config_loading


def request_context() -> influxdb_auth.InfluxRequestContext:
    """Build a stable authenticated InfluxDB context for focused probe tests."""
    return influxdb_auth.InfluxRequestContext(
        base_url="https://influx.example.invalid",
        config={"org": "IHV"},
        headers={"Authorization": "Token fake"},
        auth_mode="token",
        ssl_context=None,
    )


class _JsonResponse(BytesIO):
    """Provide the context-manager response shape used by urllib."""

    def __enter__(self) -> _JsonResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_influxdb_direct_owners_replace_the_common_facade() -> None:
    """Keep authentication, REST, and annotated Flux responsibilities independently owned."""

    assert find_spec("dashboard.influxdb.influxdb_common") is None
    assert set(influxdb_auth.__all__) == {
        "INFLUXDB_CREDENTIALS_PATH",
        "InfluxRequestContext",
        "basic_auth_header",
        "build_auth_headers",
        "load_config",
        "load_request_context",
        "organization_query_params",
        "signin_session_headers",
    }
    assert set(influxdb_api.__all__) == {
        "api_empty_request",
        "api_get_json",
        "api_json_request",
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

    def urlopen(request: Request, *, context: object) -> _JsonResponse:
        observed.update(request=request, context=context)
        return _JsonResponse(b'{"token": "created"}')

    monkeypatch.setattr(influxdb_api, "urlopen", urlopen)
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

    def urlopen(request: Request, *, context: object) -> _JsonResponse:
        observed.update(request=request, context=context)
        response = _JsonResponse(b"")
        response.status = 204
        return response

    monkeypatch.setattr(influxdb_api, "urlopen", urlopen)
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


def test_operator_read_token_contract_is_exact_and_replaces_stale_session_auth(
    tmp_path: Path,
) -> None:
    """Provision one bucket-read scope and keep the ignored config token-only and private."""

    payload = authorization_payload(org_id="org-1", bucket_id="bucket-1")
    assert payload == {
        "description": AUTHORIZATION_DESCRIPTION,
        "orgID": "org-1",
        "permissions": [
            {
                "action": "read",
                "resource": {"id": "bucket-1", "type": "buckets"},
            }
        ],
    }
    matches = matching_authorization_ids(
        [
            {
                "description": AUTHORIZATION_DESCRIPTION,
                "id": "auth-1",
                "permissions": payload["permissions"],
                "status": "active",
            },
            {
                "description": "another token",
                "id": "auth-2",
                "permissions": payload["permissions"],
                "status": "active",
            },
        ],
        bucket_id="bucket-1",
    )
    assert matches == ["auth-1"]

    original = {
        "url": "https://influx.example.invalid",
        "org_id": "org-1",
        "auth": {
            "username": "stale-user",
            "password": "stale-password",
            "token_write": "separate-write-token",
        },
    }
    updated = config_with_read_token(original, "new-read-token")
    assert original["auth"]["password"] == "stale-password"
    assert updated["query_path"] == "/public/api/v2/query"
    assert updated["auth"] == {
        "token_write": "separate-write-token",
        "token_read": "new-read-token",
    }

    config_path = tmp_path / "influx.secret.yaml"
    write_private_config(config_path, updated)
    assert influxdb_auth.load_config(config_path) == updated
    assert config_path.stat().st_mode & 0o077 == 0


def test_operator_read_token_rejects_same_description_with_broader_scope() -> None:
    """Fail closed instead of silently rotating an ambiguously scoped authorization."""

    with pytest.raises(ValueError, match="unexpected permissions"):
        matching_authorization_ids(
            [
                {
                    "description": AUTHORIZATION_DESCRIPTION,
                    "id": "auth-1",
                    "permissions": [
                        {
                            "action": "read",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        },
                        {
                            "action": "write",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        },
                    ],
                    "status": "active",
                }
            ],
            bucket_id="bucket-1",
        )


def test_bucket_permission_matcher_preserves_contained_and_exact_scope_policy() -> None:
    """Share permission traversal without widening exact operator-read authorization."""

    authorization = {
        "permissions": [
            {
                "action": "write",
                "resource": {"id": "bucket-1", "type": "buckets"},
            },
            {
                "action": "read",
                "resource": {"id": "bucket-1", "type": "buckets"},
            },
        ]
    }

    assert influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="write",
        bucket_id="bucket-1",
    )
    assert not influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="read",
        bucket_id="bucket-1",
        exact=True,
    )
    assert not influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="write",
        bucket_id="another-bucket",
    )


def test_operator_read_token_write_probe_uses_an_empty_exact_bucket_write(
    monkeypatch,
) -> None:
    """Prove read-only scope without creating a measurement or sharing write credentials."""

    observed: dict[str, object] = {}

    def post_line_protocol(endpoint: str, **kwargs):
        observed.update(endpoint=endpoint, **kwargs)
        return type("Response", (), {"status": 401})()

    monkeypatch.setattr(
        rotate_operator_read_token,
        "post_line_protocol",
        post_line_protocol,
    )

    status = rotate_operator_read_token._write_probe_status(
        request_context(),
        token="read-token",
        org_id="org-1",
        bucket_name="ihv",
    )

    assert status == 401
    assert observed == {
        "endpoint": (
            "https://influx.example.invalid/api/v2/write?org=org-1&bucket=ihv&precision=ns"
        ),
        "payload": b"",
        "timeout": 20,
        "token": "read-token",
    }


def test_influxdb_flux_query_supports_only_the_primary_read_token_path(monkeypatch) -> None:
    """Route new read-only authorizations to primary without admitting arbitrary API paths."""

    observed: dict[str, object] = {}

    def urlopen(request: Request, *, context: object) -> _JsonResponse:
        observed.update(request=request, context=context)
        return _JsonResponse(b",result,table,_time\n,,0,2026-08-21T06:00:00Z\n")

    monkeypatch.setattr(influxdb_flux, "urlopen", urlopen)
    context = request_context()
    primary_context = influxdb_auth.InfluxRequestContext(
        base_url=context.base_url,
        config={**context.config, "query_path": "/public/api/v2/query"},
        headers=context.headers,
        auth_mode=context.auth_mode,
        ssl_context=context.ssl_context,
    )

    influxdb_flux.api_flux_query(
        primary_context,
        'from(bucket: "ihv") |> range(start: -1h)',
    )

    request = observed["request"]
    assert isinstance(request, Request)
    assert "/public/api/v2/query?org=IHV" in request.full_url
    with pytest.raises(ValueError, match="Unsupported InfluxDB query path"):
        influxdb_flux.api_flux_query(
            influxdb_auth.InfluxRequestContext(
                base_url=context.base_url,
                config={**context.config, "query_path": "/api/v2/authorizations"},
                headers=context.headers,
                auth_mode=context.auth_mode,
                ssl_context=context.ssl_context,
            ),
            'from(bucket: "ihv") |> range(start: -1h)',
        )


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
    assert config_loading.build_ssl_context(inventory_config) is not None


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


def test_influxdb_flux_query_helpers_share_org_validation() -> None:
    """Keep direct probe owners off the shared transport's public facade surface."""
    context = influxdb_auth.InfluxRequestContext(
        base_url="https://influx.example.invalid",
        config={"auth": {}},
        headers={"Authorization": "Token fake"},
        auth_mode="token",
        ssl_context=None,
    )

    assert not hasattr(influxdb_bucket_inventory, "api_flux_query")
    assert not hasattr(influxdb_variables, "api_flux_query")
    assert not hasattr(influxdb_bucket_inventory, "api_get_json")
    with pytest.raises(ValueError, match="InfluxDB config requires org_id or org"):
        influxdb_flux.api_flux_query(
            context,
            'from(bucket: "ihv") |> range(start: -1d)',
        )


def test_influxdb_measurement_helpers_share_one_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep both probe flows on one shared measurement query helper."""
    calls: list[tuple[influxdb_auth.InfluxRequestContext, str]] = []

    def fake_api_flux_query(
        context: influxdb_auth.InfluxRequestContext,
        query: str,
    ) -> str:
        """Stub InfluxDB flux query that records calls and returns sample measurements."""
        calls.append((context, query))
        return ",result,table,_value\n,,0,device_uplink\n,,0,device_status\n"

    monkeypatch.setattr(influxdb_flux, "api_flux_query", fake_api_flux_query)
    context = request_context()
    assert not hasattr(influxdb_bucket_inventory, "measurement_names")
    assert not hasattr(influxdb_variable_inventory, "measurement_names")

    inventory_measurements = influxdb_flux.measurement_names(
        context,
        bucket_name="ihv",
        range_start="-30d",
    )
    variable_measurements = influxdb_flux.measurement_names(
        context,
        bucket_name="ihv",
        range_start="-30d",
    )

    assert inventory_measurements == ["device_status", "device_uplink"]
    assert variable_measurements == ["device_status", "device_uplink"]
    assert len(calls) == 2
    assert all(
        query == 'import "influxdata/influxdb/schema"\n\n'
        'schema.measurements(bucket: "ihv", start: -30d)'
        for _, query in calls
    )


def test_bucket_inventory_reuses_one_loaded_request_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass the canonical context through bucket, measurement, and field discovery."""
    context = request_context()
    calls: list[object] = []

    monkeypatch.setattr(influxdb_bucket_inventory, "load_request_context", lambda _: context)
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "_api_get_json",
        lambda received_context, path: (
            calls.append((received_context, path))
            or {"buckets": [{"id": "bucket-1", "name": "ihv"}]}
        ),
    )
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "_measurement_names",
        lambda received_context, *, bucket_name, range_start: (
            calls.append((received_context, bucket_name, range_start)) or ["device_uplink"]
        ),
    )
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "field_names",
        lambda **kwargs: calls.append(kwargs) or ["rssi"],
    )

    inventory = influxdb_bucket_inventory.collect_inventory(Path("influx.yaml"), "-30d")

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["buckets"][0]["measurements"] == [
        {"name": "device_uplink", "fields": ["rssi"]},
    ]
    assert calls[0] == (context, "/api/v2/buckets?org=IHV")
    assert all(call[0] is context for call in calls[:2])
    assert calls[2]["request_context"] is context


def test_variable_probe_reuses_one_loaded_request_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass one context through measurement and shared tag-schema discovery."""
    context = request_context()
    calls: list[object] = []

    def fake_api_flux_query(
        received_context: influxdb_auth.InfluxRequestContext,
        query: str,
    ) -> str:
        calls.append((received_context, query))
        value = "device_name" if "measurementTagKeys" in query else "sensor-1"
        return f",result,table,_value\n,,0,{value}\n"

    monkeypatch.setattr(influxdb_variable_inventory, "load_request_context", lambda _: context)
    monkeypatch.setattr(
        influxdb_variable_inventory,
        "_measurement_names",
        lambda received_context, *, bucket_name, range_start: (
            calls.append((received_context, bucket_name, range_start)) or ["device_uplink"]
        ),
    )
    monkeypatch.setattr(
        influxdb_variable_inventory,
        "_api_flux_query",
        fake_api_flux_query,
    )

    inventory = influxdb_variable_inventory.collect_inventory(
        Path("influx.yaml"), "ihv", "-30d"
    )

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["measurements"] == [
        {"name": "device_uplink", "tags": [{"name": "device_name", "values": ["sensor-1"]}]},
    ]
    assert all(call[0] is context for call in calls)
    assert calls[1][1] == (
        'import "influxdata/influxdb/schema"\n\n'
        "schema.measurementTagKeys(\n"
        '  bucket: "ihv",\n'
        '  measurement: "device_uplink",\n'
        "  start: -30d,\n"
        ")"
    )
    assert calls[2][1] == (
        'import "influxdata/influxdb/schema"\n\n'
        "schema.measurementTagValues(\n"
        '  bucket: "ihv",\n'
        '  measurement: "device_uplink",\n'
        '  tag: "device_name",\n'
        "  start: -30d,\n"
        ")"
    )


def test_render_influxdb_variables_markdown_handles_empty_values_and_system_tags() -> None:
    """Render tag inventories cleanly and keep system-tag filtering behavior explicit."""
    assert influxdb_variable_inventory.is_system_tag("_measurement") is True
    assert influxdb_variable_inventory.is_system_tag("device_name") is False

    inventory = {
        "base_url": "https://influx.example.invalid",
        "bucket": "ihv",
        "range_start": "-30d",
        "auth_mode": "session",
        "global_tags": [
            {
                "name": "device_name",
                "measurements": ["device_uplink"],
                "values": ["sensor-1", "sensor-2"],
            }
        ],
        "measurements": [
            {
                "name": "device_uplink",
                "tags": [
                    {"name": "device_name", "values": ["sensor-1", "sensor-2"]},
                    {"name": "empty_tag", "values": []},
                ],
            }
        ],
    }

    rendered = influxdb_variable_markdown.render_variables_markdown(inventory)

    assert "# InfluxDB Variables" in rendered
    assert "- `device_name` (1 measurements): `sensor-1`, `sensor-2`" in rendered
    assert "- `empty_tag`: No values returned" in rendered


def test_influxdb_variable_owners_are_direct_without_command_forwarding() -> None:
    """Keep collection and Markdown APIs off the stable package command surface."""
    command_source = Path(influxdb_variables.__file__).read_text(encoding="utf-8")

    assert influxdb_variable_inventory.__all__ == [
        "collect_inventory",
        "is_system_tag",
    ]
    assert not hasattr(influxdb_variable_inventory, "measurement_tag_keys")
    assert not hasattr(influxdb_variable_inventory, "measurement_tag_values")
    assert influxdb_variable_markdown.__all__ == ["render_variables_markdown"]
    assert influxdb_variables.__all__ == ["main"]
    assert not set(influxdb_variable_inventory.__all__).intersection(
        influxdb_variables.__dict__
    )
    assert not set(influxdb_variable_markdown.__all__).intersection(
        influxdb_variables.__dict__
    )
    assert "collect_inventory as _collect_inventory" in command_source
    assert "render_variables_markdown as _render_variables_markdown" in command_source


def test_print_influxdb_summary_lists_bucket_measurements_and_fields(capsys) -> None:
    """Print a concise inventory summary for buckets, retention, and fields."""
    inventory = {
        "base_url": "https://influx.example.invalid",
        "auth_mode": "token",
        "buckets": [
            {
                "name": "ihv",
                "retention_seconds": 3600,
                "measurements": [
                    {
                        "name": "device_uplink",
                        "fields": ["rssi", "snr"],
                    }
                ],
            }
        ],
    }

    influxdb_inventory_summary.print_summary(inventory)
    captured = capsys.readouterr()

    assert "InfluxDB base URL: https://influx.example.invalid" in captured.out
    assert "Auth mode: token" in captured.out
    assert "- Bucket: ihv" in captured.out
    assert "Retention seconds: 3600" in captured.out
    assert "Measurement: device_uplink" in captured.out
    assert "Fields: rssi, snr" in captured.out


def test_influxdb_bucket_owners_are_direct_without_command_forwarding() -> None:
    """Keep collection and summary APIs off the stable package command surface."""
    command_source = Path(influxdb_inventory.__file__).read_text(encoding="utf-8")

    assert influxdb_bucket_inventory.__all__ == [
        "collect_inventory",
        "field_names",
        "summarize_bucket",
    ]
    assert influxdb_inventory_summary.__all__ == ["print_summary"]
    assert influxdb_inventory.__all__ == ["main"]
    assert not set(influxdb_bucket_inventory.__all__).intersection(influxdb_inventory.__dict__)
    assert not set(influxdb_inventory_summary.__all__).intersection(
        influxdb_inventory.__dict__
    )
    assert "collect_inventory as _collect_inventory" in command_source
    assert "print_summary as _print_summary" in command_source


def test_influxdb_inventory_command_keeps_domain_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass InfluxDB configuration and range through the shared command lifecycle."""

    calls: list[tuple[Path, str]] = []
    summaries: list[dict[str, object]] = []
    monkeypatch.setattr(
        influxdb_inventory,
        "_collect_inventory",
        lambda config, range_start: (
            calls.append((config, range_start)) or {"service": "influxdb"}
        ),
    )
    monkeypatch.setattr(influxdb_inventory, "_print_summary", summaries.append)

    assert influxdb_inventory.main(("--config", "influx.yaml", "--range-start", "-30d")) == 0
    assert calls == [(Path("influx.yaml"), "-30d")]
    assert summaries == [{"service": "influxdb"}]


def test_operator_read_token_rollout_proves_least_privilege_and_fresh_readback() -> None:
    """Retain credential-free live proof for the installed operator authorization."""

    report = json.loads(
        (
            Path(__file__).parents[1] / "dashboard/influxdb/operator-read-token-rollout.json"
        ).read_text(encoding="utf-8")
    )

    assert report["credentials_in_report"] is False
    assert report["rotated"] is True
    assert report["auth_mode"] == "token"
    assert report["bucket_name"] == "ihv"
    assert report["permission_actions"] == ["read"]
    assert report["permission_resource_types"] == ["buckets"]
    assert report["write_probe_http_status"] in {401, 403}
    assert report["previous_authorizations"] == report["revoked_authorizations"]
    assert report["freshest_device_uplink"].startswith("2026-")
    assert not {"token", "password", "headers"}.intersection(report)
