"""Regression tests for the InfluxDB probe Flux query and measurement owners."""

from __future__ import annotations

from urllib.request import Request

import pytest

from sensors.influxdb.management import (
    influxdb_auth,
    influxdb_bucket_inventory,
    influxdb_flux,
    influxdb_variables,
)
from sensors.transport import http_transport
from tests.support.influxdb_management_support import request_context
from tests.support.http_response_support import FakeHTTPResponse


def test_influxdb_flux_query_supports_only_the_primary_read_token_path(monkeypatch) -> None:
    """Route new read-only authorizations to primary without admitting arbitrary API paths."""

    observed: dict[str, object] = {}

    def urlopen(request: Request, *, context: object = None) -> FakeHTTPResponse:
        observed.update(request=request, context=context)
        return FakeHTTPResponse(b",result,table,_time\n,,0,2026-08-21T06:00:00Z\n")

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    context = request_context()
    primary_context = influxdb_auth.InfluxRequestContext(
        base_url=context.base_url,
        config={**context.config, "query_path": "/primary/api/v2/query"},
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
    assert "/primary/api/v2/query?org=IHV" in request.full_url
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
