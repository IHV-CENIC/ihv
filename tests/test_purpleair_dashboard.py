"""Regression coverage for the public PurpleAir ThingsBoard dashboard."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from dashboard.purpleair import dashboard_chart_specs as specs
from dashboard.purpleair import dashboard_generation, dashboard_provisioning
from dashboard.purpleair.dashboard_generation import build_public_dashboard
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from scripts.json_helpers import load_json_object


DEVICE_ID = "984f66e0-8f67-11f1-8f07-39f8212df08f"
ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"


def _session() -> ThingsBoardSession:
    """Return a representative authenticated ThingsBoard session."""

    return ThingsBoardSession(
        base_url="https://thingsboard.example.test",
        headers={"X-Authorization": "Bearer token"},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )


def test_chart_specs_are_immutable_and_absent_from_the_generation_surface() -> None:
    """Keep chart policy on its direct owner without generator forwarding exports."""

    generation_source = Path(dashboard_generation.__file__).read_text(encoding="utf-8")

    assert [chart.slug for chart in specs.CHART_SPECS] == [
        "pm2-5",
        "pm1-0",
        "pm10-0",
        "temperature",
        "humidity",
        "pressure",
        "confidence",
    ]
    assert all(isinstance(chart, specs.ChartSpec) for chart in specs.CHART_SPECS)
    with pytest.raises(FrozenInstanceError):
        specs.CHART_SPECS[0].title = "Changed"
    assert dashboard_generation.__all__ == ["build_public_dashboard"]
    assert "ChartSpec(" not in generation_source
    for name in specs.__all__:
        assert name not in dashboard_generation.__dict__


def test_generated_public_dashboard_preserves_independent_particulate_channels() -> None:
    """Keep every particulate chart bound to both source laser-counter channels."""

    payload = build_public_dashboard(
        load_json_object(Path("dashboard/thingsboard/weather_station.json")),
        device_id=DEVICE_ID,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )

    assert payload["title"] == specs.DASHBOARD_TITLE
    assert set(payload) == {
        "title",
        "name",
        "image",
        "mobileHide",
        "mobileOrder",
        "configuration",
        "resources",
    }
    configuration = payload["configuration"]
    widgets = configuration["widgets"]
    assert len(widgets) == len(specs.CHART_SPECS) == 7
    particulate_names: set[str] = set()
    for widget_id, widget in widgets.items():
        assert widget["id"] == widget_id
        datasource = widget["config"]["datasources"][0]
        assert datasource["deviceId"] == DEVICE_ID
        assert datasource["name"] == "PurpleAir IHV"
        if widget["config"]["title"].startswith("PM"):
            keys = datasource["dataKeys"]
            assert [key["label"] for key in keys] == ["Channel A", "Channel B"]
            particulate_names.update(key["name"] for key in keys)
    assert particulate_names == {
        "pm1_0AtmA",
        "pm1_0AtmB",
        "pm2_5AtmA",
        "pm2_5AtmB",
        "pm10_0AtmA",
        "pm10_0AtmB",
    }


def test_generated_public_dashboard_has_bounded_public_view_settings() -> None:
    """Keep the anonymous dashboard focused, time-selectable, and efficiently aggregated."""

    payload = build_public_dashboard(
        load_json_object(Path("dashboard/thingsboard/weather_station.json")),
        device_id=DEVICE_ID,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )
    configuration = payload["configuration"]

    assert configuration["timewindow"]["aggregation"] == {
        "type": "AVG",
        "limit": 25000,
    }
    assert configuration["timewindow"]["timezone"] == "America/Los_Angeles"
    assert configuration["settings"]["showDashboardsSelect"] is False
    assert configuration["settings"]["showEntitiesSelect"] is False
    assert configuration["settings"]["showDashboardExport"] is False
    assert configuration["settings"]["showDashboardTimewindow"] is True
    layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
    assert len(layouts) == 7
    assert max(layout["col"] + layout["sizeX"] for layout in layouts.values()) == 24


def test_live_dashboard_export_is_stable_under_regeneration() -> None:
    """Keep every repository-controlled field identical after a live export round trip."""

    tracked = load_json_object(Path("dashboard/thingsboard/purpleair.json"))
    generated = build_public_dashboard(
        tracked,
        device_id=DEVICE_ID,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )

    assert generated == {field: tracked.get(field) for field in generated}


def test_environment_charts_add_estimates_and_the_proximal_atmos41_reference() -> None:
    """Compare raw and simple-corrected PurpleAir values with the nearby weather station."""

    payload = build_public_dashboard(
        load_json_object(Path("dashboard/thingsboard/weather_station.json")),
        device_id=DEVICE_ID,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )
    widgets = payload["configuration"]["widgets"].values()
    by_title = {widget["config"]["title"]: widget for widget in widgets}

    temperature = by_title["Temperature — PurpleAir vs ATMOS 41"]["config"]["datasources"]
    assert [source["deviceId"] for source in temperature] == [DEVICE_ID, ATMOS41_DEVICE_ID]
    operating_temp, estimated_temp = temperature[0]["dataKeys"]
    atmos_temp = temperature[1]["dataKeys"][0]
    assert operating_temp["usePostProcessing"] is False
    assert "postFuncBody" not in operating_temp
    assert estimated_temp["postFuncBody"] == specs.ESTIMATED_TEMPERATURE_POST_FUNC
    assert atmos_temp["name"] == "airTemperature"
    assert atmos_temp["label"] == "ATMOS 41 reference"

    humidity = by_title["Relative humidity — PurpleAir vs ATMOS 41"]["config"]["datasources"]
    operating_humidity, estimated_humidity = humidity[0]["dataKeys"]
    atmos_humidity = humidity[1]["dataKeys"][0]
    assert operating_humidity["usePostProcessing"] is False
    assert estimated_humidity["postFuncBody"] == specs.ESTIMATED_HUMIDITY_POST_FUNC
    assert atmos_humidity["name"] == "relativeHumidity"
    assert atmos_humidity["usePostProcessing"] is False


def test_atmos41_public_assignment_is_idempotent(monkeypatch) -> None:
    """Keep the public reference binding readable without repeating its mutation."""

    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        dashboard_provisioning,
        "session_request",
        lambda _session, *, path, method, payload=None: (
            calls.append((path, method)) or {"customerIsPublic": True}
        ),
    )

    assert dashboard_provisioning.ensure_atmos41_public(_session()) is False
    assert calls == [(f"/api/device/info/{ATMOS41_DEVICE_ID}", "GET")]


def test_public_assignment_is_idempotent(monkeypatch) -> None:
    """Avoid repeating the dashboard mutation after its Public assignment exists."""

    calls: list[tuple[str, str]] = []
    public_dashboard = {
        "id": {"id": "dashboard-1"},
        "assignedCustomers": [
            {
                "public": True,
                "customerId": {"id": "public-customer-1"},
            }
        ],
    }
    monkeypatch.setattr(
        dashboard_provisioning,
        "fetch_dashboard",
        lambda *_args, **_kwargs: public_dashboard,
    )
    monkeypatch.setattr(
        dashboard_provisioning,
        "session_request",
        lambda _session, *, path, method, payload=None: calls.append((path, method)),
    )

    assert dashboard_provisioning.ensure_dashboard_public(
        _session(),
        dashboard_id="dashboard-1",
    ) == (public_dashboard, False)
    assert calls == []


def test_public_assignment_uses_the_scoped_dashboard_endpoint(monkeypatch) -> None:
    """Publish only the requested dashboard and return its Public customer identity."""

    calls: list[tuple[str, str]] = []
    private_dashboard = {"id": {"id": "dashboard-1"}, "assignedCustomers": []}
    public_dashboard = {
        **private_dashboard,
        "assignedCustomers": [
            {
                "public": True,
                "customerId": {"id": "public-customer-1"},
            }
        ],
    }
    monkeypatch.setattr(
        dashboard_provisioning,
        "fetch_dashboard",
        lambda *_args, **_kwargs: private_dashboard,
    )

    def request(_session, *, path, method, payload=None):
        assert payload is None
        calls.append((path, method))
        return public_dashboard

    monkeypatch.setattr(dashboard_provisioning, "session_request", request)

    assert dashboard_provisioning.ensure_dashboard_public(
        _session(),
        dashboard_id="dashboard-1",
    ) == (public_dashboard, True)
    assert calls == [("/api/customer/public/dashboard/dashboard-1", "POST")]


def test_public_dashboard_url_includes_the_anonymous_customer_context() -> None:
    """Build the ThingsBoard route that establishes anonymous Public-customer access."""

    assert dashboard_provisioning.public_dashboard_url(
        _session(),
        dashboard_id="dashboard-1",
        public_customer_id="public-customer-1",
    ) == ("https://thingsboard.example.test/dashboard/dashboard-1?publicId=public-customer-1")
