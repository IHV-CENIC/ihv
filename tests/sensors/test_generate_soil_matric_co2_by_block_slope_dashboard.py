"""Combined soil, matric, and CO2 dashboard generator integration test."""

from __future__ import annotations

from pathlib import Path

import pytest
from sensors.dashboard.thingsboard import (
    generate_soil_matric_co2_by_block_slope_dashboard as dashboard_command,
)
from sensors.dashboard.thingsboard.generate_soil_matric_co2_by_block_slope_dashboard import (
    generate_dashboard,
)
from sensors.dashboard.thingsboard.thingsboard_metric_dashboard_generation import (
    widget_id_for_group,
)


def test_metric_dashboard_command_reuses_generated_cli_lifecycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain metric/layout policy while sharing the complete JSON command lifecycle."""

    template = tmp_path / "template.json"
    inventory = tmp_path / "inventory.json"
    mapping = tmp_path / "mapping.json"
    layout = tmp_path / "layout.json"
    output = tmp_path / "generated" / "co2.json"
    template.write_text('{"template": true}\n', encoding="utf-8")
    inventory.write_text('{"devices": ["sensor-1"]}\n', encoding="utf-8")
    mapping.write_text('{"sensor-1": "F"}\n', encoding="utf-8")
    layout.write_text('{"layout": "preserved"}\n', encoding="utf-8")
    calls: list[tuple[object, ...]] = []

    def generate(
        template_payload: dict[str, object],
        inventory_payload: dict[str, object],
        mapping_payload: dict[str, object],
        *,
        layout_dashboard: dict[str, object] | None,
        metric_filter: str,
    ) -> dict[str, object]:
        calls.append(
            (
                template_payload,
                inventory_payload,
                mapping_payload,
                layout_dashboard,
                metric_filter,
            )
        )
        return {"metric": metric_filter}

    monkeypatch.setitem(dashboard_command.main.keywords, "builder", generate)

    assert (
        dashboard_command.main(
            (
                "--template",
                str(template),
                "--telemetry-inventory",
                str(inventory),
                "--mapping",
                str(mapping),
                "--metric",
                "co2",
                "--layout-dashboard",
                str(layout),
                "--output",
                str(output),
            )
        )
        == 0
    )
    assert calls == [
        (
            {"template": True},
            {"devices": ["sensor-1"]},
            {"sensor-1": "F"},
            {"layout": "preserved"},
            "co2",
        )
    ]
    assert output.read_text(encoding="utf-8") == '{\n  "metric": "co2"\n}\n'


def test_metric_dashboard_command_resolves_metric_output_and_layout_defaults(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep metric-selected output and fallback layout policy when options are omitted."""

    template = tmp_path / "template.json"
    inventory = tmp_path / "inventory.json"
    mapping = tmp_path / "mapping.json"
    layout = tmp_path / "layout.json"
    output = tmp_path / "generated" / "co2.json"
    template.write_text('{"template": true}\n', encoding="utf-8")
    inventory.write_text('{"devices": []}\n', encoding="utf-8")
    mapping.write_text("{}\n", encoding="utf-8")
    layout.write_text('{"layout": "fallback"}\n', encoding="utf-8")
    seen: list[tuple[dict[str, object] | None, str]] = []

    def generate(*_payloads, layout_dashboard=None, metric_filter):
        seen.append((layout_dashboard, metric_filter))
        return {"metric": metric_filter}

    monkeypatch.setitem(
        dashboard_command.METRIC_SPECS,
        "co2",
        dashboard_command.MetricSpec(
            metric="co2",
            title="CO2 by Block",
            description="One CO2 widget per vineyard block group.",
            group_by_slope=False,
            output_path=output,
            layout_template_path=layout,
        ),
    )
    monkeypatch.setitem(dashboard_command.main.keywords, "builder", generate)

    assert (
        dashboard_command.main(
            (
                "--template",
                str(template),
                "--telemetry-inventory",
                str(inventory),
                "--mapping",
                str(mapping),
                "--metric",
                "co2",
            )
        )
        == 0
    )
    assert seen == [({"layout": "fallback"}, "co2")]
    assert output.read_text(encoding="utf-8") == '{\n  "metric": "co2"\n}\n'


@pytest.mark.parametrize(
    (
        "metric,layout_kind,expected_title,expected_description,"
        "expected_titles,expected_positions,expected_datasources,expected_keys"
    ),
    [
        (
            "soil",
            "soil",
            "Soil Sensors by Block/Slope",
            "One soil sensor widget per vineyard block group and slope.",
            {
                "Ca-Cc / upslope",
                "Ca-Cc / downslope",
                "P / upslope",
                "P / downslope",
            },
            {
                "Ca-Cc / upslope": (0, 0),
                "Ca-Cc / downslope": (10, 0),
                "P / upslope": (0, 14),
                "P / downslope": (10, 14),
            },
            ["Soil Sensor (Quad)", "Soil Sensor"],
            ["data_water_SOIL1", "data_water_SOIL2", "data_water_SOIL"],
        ),
        (
            "matric",
            "block",
            "Matric Sensors by Block",
            "One matric sensor widget per vineyard block group.",
            {"Ca-Cc", "P"},
            {"Ca-Cc": (0, 14), "P": (10, 14)},
            ["Soil Matric Sensor"],
            ["matric_potential"],
        ),
        (
            "co2",
            "block",
            "CO2 by Block",
            "One CO2 widget per vineyard block group.",
            {"Ca-Cc", "P"},
            {"Ca-Cc": (0, 14), "P": (10, 14)},
            ["CO2 Sensor"],
            ["data_co2"],
        ),
    ],
    ids=["soil", "matric", "co2"],
)
def test_generate_dashboard_groups_sensors_by_metric_and_layout(
    metric,
    layout_kind,
    expected_title,
    expected_description,
    expected_titles,
    expected_positions,
    expected_datasources,
    expected_keys,
) -> None:
    """Group generated widgets by metric while preserving the template layout shell."""
    template = {
        "title": "Soil Sensors",
        "name": "Soil Sensors",
        "configuration": {
            "description": "",
            "widgets": {
                "template-widget": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {
                        "title": "Template",
                        "datasources": [
                            {
                                "deviceId": "template-device",
                                "name": "",
                                "dataKeys": [{"name": "data_water_SOIL", "label": "Template"}],
                            }
                        ],
                        "settings": {
                            "legendConfig": {},
                            "yAxis": {},
                        },
                    },
                }
            },
            "states": {
                "default": {
                    "name": "Soil Sensors",
                    "layouts": {"main": {"widgets": {"template-widget": {}}}},
                }
            },
            "settings": {"showEntitiesSelect": True},
        },
    }
    telemetry_inventory = {
        "devices": [
            {
                "id": "soil-up",
                "name": "SE01-LS-2",
                "timeseries_keys": ["data_water_SOIL"],
            },
            {
                "id": "matric-up",
                "name": "SDI-12-LS-US915-1",
                "timeseries_keys": ["matric_potential"],
            },
            {
                "id": "co2-up",
                "name": "EM500-CO2-915M-1",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-down",
                "name": "SE0X-LS-1",
                "timeseries_keys": ["data_water_SOIL1", "data_water_SOIL2"],
            },
            {
                "id": "co2-down",
                "name": "EM500-CO2-915M-8",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-ca",
                "name": "SE0X-LS-2",
                "timeseries_keys": ["data_water_SOIL1", "data_water_SOIL2"],
            },
            {
                "id": "co2-ca",
                "name": "EM500-CO2-915M-2",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-cc",
                "name": "SE01-LS-1",
                "timeseries_keys": ["data_water_SOIL"],
            },
            {
                "id": "co2-cc",
                "name": "EM500-CO2-915M-9",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "matric-cc",
                "name": "SDI-12-LS-US915-2",
                "timeseries_keys": ["matric_potential"],
            },
        ]
    }
    mapping = {
        "by_block": {"P": {}, "Cc": {}, "I": {}},
        "by_device_name": {
            "SE01-LS-2": {"block": "P", "slope": "upslope", "label": "Soil Sensor - P"},
            "SDI-12-LS-US915-1": {
                "block": "P",
                "slope": "upslope",
                "label": "Soil Matric Sensor - P",
            },
            "EM500-CO2-915M-1": {
                "block": "P",
                "slope": "upslope",
                "label": "CO2 Sensor - P",
            },
            "SE0X-LS-1": {
                "block": "P",
                "slope": "downslope",
                "label": "Soil Sensor (Quad) - P",
            },
            "EM500-CO2-915M-8": {
                "block": "P",
                "slope": "downslope",
                "label": "CO2 Sensor - P",
            },
            "SE0X-LS-2": {
                "block": "Ca",
                "slope": "upslope",
                "label": "Soil Sensor (Quad) - Ca",
            },
            "EM500-CO2-915M-2": {
                "block": "Ca",
                "slope": "upslope",
                "label": "CO2 Sensor - Ca",
            },
            "SE01-LS-1": {
                "block": "Cc",
                "slope": "downslope",
                "label": "Soil Sensor - Cc",
            },
            "EM500-CO2-915M-9": {
                "block": "Cc",
                "slope": "downslope",
                "label": "CO2 Sensor - Cc",
            },
            "SDI-12-LS-US915-2": {
                "block": "Cc",
                "slope": "downslope",
                "label": "Soil Matric Sensor - Cc",
            },
        },
    }
    soil_layout_dashboard = {
        "configuration": {
            "widgets": {
                "widget-ca-cc-up": {"config": {"title": "Ca-Cc / upslope"}},
                "widget-ca-cc-down": {"config": {"title": "Ca-Cc / downslope"}},
                "widget-p-up": {"config": {"title": "P / upslope"}},
                "widget-p-down": {"config": {"title": "P / downslope"}},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "widget-ca-cc-up": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 0,
                                },
                                "widget-ca-cc-down": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 0,
                                },
                                "widget-p-up": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 14,
                                },
                                "widget-p-down": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 14,
                                },
                            }
                        }
                    }
                }
            },
        }
    }
    block_layout_dashboard = {
        "configuration": {
            "widgets": {
                "widget-ca-cc": {"config": {"title": "Ca-Cc"}},
                "widget-p": {"config": {"title": "P"}},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "widget-ca-cc": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 14,
                                },
                                "widget-p": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 14,
                                },
                            }
                        }
                    }
                }
            },
        }
    }

    layout_dashboard = (
        soil_layout_dashboard if layout_kind == "soil" else block_layout_dashboard
    )
    generated = generate_dashboard(
        template,
        telemetry_inventory,
        mapping,
        layout_dashboard=layout_dashboard,
        metric_filter=metric,
    )
    widgets = list(generated["configuration"]["widgets"].values())

    assert generated["title"] == expected_title
    assert generated["name"] == expected_title
    assert generated["configuration"]["description"] == expected_description
    assert generated["configuration"]["settings"]["showEntitiesSelect"] is False
    assert generated["configuration"]["states"]["default"]["name"] == expected_title

    actual_titles = {widget["config"]["title"] for widget in widgets}
    assert actual_titles == expected_titles

    for widget in widgets:
        ds_names = [ds["name"] for ds in widget["config"]["datasources"]]
        for name in ds_names:
            assert name in expected_datasources
        for ds in widget["config"]["datasources"]:
            for key in ds["dataKeys"]:
                assert key["name"] in expected_keys
                if (
                    key["name"].startswith("data_water_SOIL")
                    and key["name"] != "data_water_SOIL"
                ):
                    assert "Depth" not in key["label"]
                    assert "Lateral position" in key["label"]

    layout = generated["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]
    for widget in widgets:
        title = widget["config"]["title"]
        if " / " in title:
            block, slope = title.split(" / ")
            widget_id = widget_id_for_group(block, slope)
        else:
            widget_id = widget_id_for_group(title)
        assert widget_id in layout
        cell = layout[widget_id]
        assert cell["sizeX"] == 14
        assert cell["sizeY"] == 10
        assert (cell["row"], cell["col"]) == expected_positions[title]

    if metric == "matric":
        cc_widget = next(widget for widget in widgets if widget["config"]["title"] == "Ca-Cc")
        assert [
            datasource["deviceId"] for datasource in cc_widget["config"]["datasources"]
        ] == ["matric-cc"]
