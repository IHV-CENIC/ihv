"""Regression tests for InfluxDB dashboard probe helpers."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from urllib.request import Request

import pytest

from dashboard.influxdb import (
    influxdb_bucket_inventory,
    influxdb_common,
    influxdb_inventory,
    influxdb_inventory_summary,
    influxdb_variable_inventory,
    influxdb_variable_markdown,
    influxdb_variables,
)
from scripts import config_loading


def request_context() -> influxdb_common.InfluxRequestContext:
    """Build a stable authenticated InfluxDB context for focused probe tests."""
    return influxdb_common.InfluxRequestContext(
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


def test_influxdb_json_request_owns_get_and_post_transport(monkeypatch) -> None:
    """Encode authenticated JSON POSTs on the same owner used by API GETs."""

    observed: dict[str, object] = {}

    def urlopen(request: Request, *, context: object) -> _JsonResponse:
        observed.update(request=request, context=context)
        return _JsonResponse(b'{"token": "created"}')

    monkeypatch.setattr(influxdb_common, "urlopen", urlopen)
    context = request_context()

    result = influxdb_common.api_json_request(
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

    inventory_config = influxdb_common.load_config(config_path)
    variables_config = influxdb_common.load_config(config_path)
    expected_auth_header = "Basic cmVhZGVyOnNlY3JldA=="

    assert inventory_config == variables_config
    assert influxdb_common.basic_auth_header(inventory_config) == expected_auth_header
    assert influxdb_common.basic_auth_header(variables_config) == expected_auth_header
    assert influxdb_common.build_auth_headers(inventory_config) == (
        {"Authorization": expected_auth_header},
        "basic-bootstrap",
    )
    assert influxdb_common.build_auth_headers(variables_config) == (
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

    context = influxdb_common.load_request_context(config_path)

    assert context.base_url == "https://influx.example.invalid"
    assert context.headers == {"Authorization": "Token token-value"}
    assert context.auth_mode == "token"
    assert influxdb_common.organization_query_params(context.config) == {"orgID": "org-123"}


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
        influxdb_common,
        "signin_session_headers",
        lambda **_: ({"Cookie": "sid=abc"}, "session"),
    )

    context = influxdb_common.load_request_context(config_path)

    assert context.headers == {"Cookie": "sid=abc"}
    assert context.auth_mode == "session"


def test_influxdb_flux_query_helpers_share_org_validation() -> None:
    """Keep direct probe owners off the shared transport's public facade surface."""
    context = influxdb_common.InfluxRequestContext(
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
        influxdb_common.api_flux_query(
            context,
            'from(bucket: "ihv") |> range(start: -1d)',
        )


def test_influxdb_measurement_helpers_share_one_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep both probe flows on one shared measurement query helper."""
    calls: list[tuple[influxdb_common.InfluxRequestContext, str]] = []

    def fake_api_flux_query(
        context: influxdb_common.InfluxRequestContext,
        query: str,
    ) -> str:
        """Stub InfluxDB flux query that records calls and returns sample measurements."""
        calls.append((context, query))
        return ",result,table,_value\n,,0,device_uplink\n,,0,device_status\n"

    monkeypatch.setattr(influxdb_common, "api_flux_query", fake_api_flux_query)
    context = request_context()
    assert not hasattr(influxdb_bucket_inventory, "measurement_names")
    assert not hasattr(influxdb_variable_inventory, "measurement_names")

    inventory_measurements = influxdb_common.measurement_names(
        context,
        bucket_name="ihv",
        range_start="-30d",
    )
    variable_measurements = influxdb_common.measurement_names(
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
    """Pass the canonical context through measurement, tag-key, and tag-value discovery."""
    context = request_context()
    calls: list[object] = []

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
        "measurement_tag_keys",
        lambda **kwargs: calls.append(kwargs) or ["device_name"],
    )
    monkeypatch.setattr(
        influxdb_variable_inventory,
        "measurement_tag_values",
        lambda **kwargs: calls.append(kwargs) or ["sensor-1"],
    )

    inventory = influxdb_variable_inventory.collect_inventory(
        Path("influx.yaml"), "ihv", "-30d"
    )

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["measurements"] == [
        {"name": "device_uplink", "tags": [{"name": "device_name", "values": ["sensor-1"]}]},
    ]
    assert all(call[0] is context for call in calls[:1])
    assert calls[1]["request_context"] is context
    assert calls[2]["request_context"] is context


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
        "measurement_tag_keys",
        "measurement_tag_values",
    ]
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
