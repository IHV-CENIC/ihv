"""Unit and ownership-boundary coverage for GDD chart-series policy."""

from __future__ import annotations

import copy
import inspect
from pathlib import Path

import pytest

import sensors.dashboard.thingsboard.gdd.dashboard_series as series
import sensors.dashboard.thingsboard.gdd.dashboard_widgets as widgets
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts,
)


def _data_key_template() -> dict[str, object]:
    """Return a representative ThingsBoard telemetry-key template."""
    return {
        "name": "template",
        "label": "Template",
        "color": "#000000",
        "units": "template-unit",
        "decimals": 2,
        "_hash": "template-hash",
        "postFuncBody": "return value;",
        "settings": {
            "yAxisId": "default",
            "type": "line",
        },
    }


def test_temperature_data_key_clones_and_applies_post_processing_policy() -> None:
    """Keep temperature-series mutation inside the direct policy owner."""
    template = _data_key_template()
    original = copy.deepcopy(template)

    data_key = series.build_post_processed_temperature_key(
        template,
        label="Daily mean",
        color="#ef5350",
        units="°C",
        post_func_body=series.SEASON_TEMPERATURE_POST_FUNC,
        axis_id="temperature",
        chart_type="line",
    )

    assert template == original
    assert data_key["name"] == "airTemperature"
    assert data_key["label"] == "Daily mean"
    assert data_key["color"] == "#ef5350"
    assert data_key["units"] == "°C"
    assert data_key["decimals"] == 1
    assert "_hash" not in data_key
    assert data_key["usePostProcessing"] is True
    assert data_key["postFuncBody"] == series.SEASON_TEMPERATURE_POST_FUNC
    assert data_key["settings"] == {
        "yAxisId": "temperature",
        "type": "line",
    }


def test_gdd_data_key_removes_stale_post_processing_for_direct_reads() -> None:
    """Prevent a cloned template script from changing materialized GDD telemetry."""
    template = _data_key_template()

    data_key = series.build_gdd_data_key(
        template,
        key_name="dailyGddKsts",
        label="KSTS daily GDD",
        color="#90caf9",
        axis_id="dailyGdd",
        chart_type="bar",
    )

    assert data_key["name"] == "dailyGddKsts"
    assert data_key["units"] == "°F-day"
    assert data_key["decimals"] == 1
    assert data_key["usePostProcessing"] is False
    assert "postFuncBody" not in data_key
    assert data_key["settings"] == {
        "yAxisId": "dailyGdd",
        "type": "bar",
    }


def test_public_data_key_builders_share_chart_constructor() -> None:
    """Keep common cloning and chart configuration in one private owner."""
    constructor_source = inspect.getsource(series._build_chart_data_key)

    assert "build_data_key(" in constructor_source
    assert "configure_data_key_post_processing(" in constructor_source
    for builder in (
        series.build_post_processed_temperature_key,
        series.build_gdd_data_key,
    ):
        builder_source = inspect.getsource(builder)
        assert "return _build_chart_data_key(" in builder_source
        assert "build_data_key(" not in builder_source


def test_cumulative_gdd_datasource_normalizes_nested_line_style() -> None:
    """Keep shared block-chart stroke policy in the direct GDD series owner."""

    template = _data_key_template()
    settings = template["settings"]
    assert isinstance(settings, dict)
    settings["lineSettings"] = {"lineType": "solid", "showLine": True}
    settings["lineType"] = "legacy-top-level-value"
    original = copy.deepcopy(template)

    datasource_template = {"name": "old", "deviceId": "old-device", "extra": {"keep": True}}
    datasource_before = copy.deepcopy(datasource_template)
    datasource = series.CumulativeGddSeries(
        name="Corrected weather",
        device_id="weather-device",
        key_name="cumulativeGdd",
        label="Corrected cumulative GDD",
        color="#2e7d32",
        dashed=True,
    ).datasource(ChartWidgetTemplateParts({}, {}, datasource_template, template))
    (data_key,) = datasource["dataKeys"]

    assert datasource["name"] == "Corrected weather"
    assert datasource["deviceId"] == "weather-device"
    assert datasource["extra"] == {"keep": True}
    datasource["extra"]["keep"] = False
    assert datasource_template == datasource_before
    assert template == original
    assert data_key["settings"] == {
        "yAxisId": "default",
        "type": "line",
        "lineSettings": {"lineType": "dashed", "showLine": True},
    }


def test_configure_gdd_axes_replaces_template_axis_and_updates_legend() -> None:
    """Keep daily and cumulative scales independent without mutating the template axis."""
    default_axis = {
        "id": "default",
        "label": "Template",
        "position": "left",
        "units": "template-unit",
        "decimals": 2,
        "ticks": {"show": True},
    }
    config = {
        "settings": {
            "yAxes": {"default": default_axis},
            "legendConfig": {
                "showMin": True,
                "showMax": False,
                "showAvg": True,
                "showTotal": True,
                "showLatest": False,
            },
        }
    }

    series.configure_gdd_axes(config)

    assert default_axis["id"] == "default"
    axes = config["settings"]["yAxes"]
    assert axes["dailyGdd"] == {
        **default_axis,
        "id": "dailyGdd",
        "label": "Daily GDD",
        "position": "left",
        "units": "°F-day",
        "decimals": 1,
    }
    assert axes["seasonalGdd"] == {
        **default_axis,
        "id": "seasonalGdd",
        "label": "Cumulative GDD",
        "position": "right",
        "units": "°F-day",
        "decimals": 1,
    }
    assert config["settings"]["legendConfig"] == {
        "showMin": False,
        "showMax": True,
        "showAvg": False,
        "showTotal": False,
        "showLatest": True,
    }


def test_series_policy_rejects_missing_template_mappings() -> None:
    """Preserve caller-facing errors for malformed key and chart templates."""
    with pytest.raises(ValueError, match="GDD data-key template has no settings"):
        series.build_gdd_data_key(
            {},
            key_name="dailyGdd",
            label="Daily GDD",
            color="#f9a825",
            axis_id="dailyGdd",
            chart_type="bar",
        )

    with pytest.raises(ValueError, match="GDD chart template has no Y axes"):
        series.configure_gdd_axes({"settings": {}})

    with pytest.raises(ValueError, match="has no lineSettings object"):
        series.CumulativeGddSeries(
            name="weather",
            device_id="weather-device",
            key_name="cumulativeGdd",
            label="Cumulative GDD",
            color="#2e7d32",
        ).datasource(ChartWidgetTemplateParts({}, {}, {}, _data_key_template()))


def test_widget_owner_imports_series_policy_without_reexporting_it() -> None:
    """Keep widget assembly dependent on, but distinct from, series policy."""
    source = Path(widgets.__file__).read_text(encoding="utf-8")

    assert "gdd.dashboard_series import" in source
    assert "_build_gdd_data_key(" in source
    assert "_build_temperature_data_key(" in source
    assert "_configure_gdd_axes(" in source
    assert "_direct_gdd_key" not in source
    assert "_post_processed_key" not in source
    for policy_name in series.__all__:
        assert policy_name not in widgets.__dict__
