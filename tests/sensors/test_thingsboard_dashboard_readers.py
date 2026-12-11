"""Regression coverage for generated ThingsBoard dashboard owner boundaries."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from types import ModuleType

import pytest

from sensors.dashboard.thingsboard import thingsboard_dashboard_helpers as dashboard_readers
from sensors.dashboard.thingsboard import (
    thingsboard_dashboard_templates as dashboard_templates,
)
from sensors.thingsboard import thingsboard_datasource_payloads as datasource_payloads
from sensors.dashboard.thingsboard import thingsboard_template_payloads as template_payloads
from sensors.dashboard.thingsboard import thingsboard_widget_shells as widget_shells
from sensors.dashboard.thingsboard import (
    thingsboard_generated_dashboard_export as generated_exports,
)
from sensors.dashboard.thingsboard import (
    growing_degree_days_dashboard_generation as gdd_generation,
)
from sensors.dashboard.thingsboard import (
    weather_station_dashboard_generation as weather_generation,
)


def test_dashboard_readers_and_template_extractors_have_direct_public_surfaces() -> None:
    """Existing-layout readers must not retain strict generated-template traversal."""

    assert set(dashboard_readers.__all__) == {
        "DashboardLayoutSource",
        "dashboard_layout_source",
        "widget_size_from_payload",
    }
    assert set(dashboard_templates.__all__) == {
        "ChartWidgetTemplateParts",
        "chart_widget_template_parts",
    }
    assert set(template_payloads.__all__) == {
        "first_datakey",
        "first_datasource",
        "first_layout_payload",
        "first_widget_payload",
        "widget_datasources",
    }
    assert set(generated_exports.__all__) == {
        "DashboardLayoutSections",
        "GeneratedDashboardCliExtension",
        "GeneratedDashboardCliInvocation",
        "GeneratedDashboardExport",
        "GeneratedDashboardJsonInput",
        "prepare_generated_dashboard_export",
        "replace_generated_dashboard_widgets",
        "run_generated_dashboard_cli",
        "run_generated_dashboard_main",
        "write_generated_dashboard_from_json",
    }
    for name in (*dashboard_templates.__all__, *template_payloads.__all__):
        assert name not in dashboard_readers.__dict__
    for name in dashboard_readers.__all__:
        assert name not in dashboard_templates.__dict__
        assert name not in template_payloads.__dict__
    for name in template_payloads.__all__:
        assert name not in dashboard_templates.__dict__
    for name in generated_exports.__all__:
        assert name not in dashboard_templates.__dict__
    assert find_spec("sensors.thingsboard.thingsboard_generated_dashboard_helpers") is None


@pytest.mark.parametrize(
    ("module", "builder"),
    (
        (gdd_generation, gdd_generation.build_growing_degree_days_dashboard),
        (weather_generation, weather_generation.build_weather_station_dashboard),
    ),
)
def test_simple_generated_dashboard_commands_bind_shared_cli(
    module: ModuleType,
    builder: object,
) -> None:
    """Keep the simple generator entrypoints as direct shared-owner policy bindings."""

    main = module.main
    assert main.func is generated_exports.run_generated_dashboard_cli
    assert main.args == (builder,)
    assert main.keywords == {"description": module.__doc__}
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "def main(" not in source
    assert "main = partial(" in source


def test_generated_dashboard_main_owns_successful_source_build_and_output_io(
    tmp_path: Path,
) -> None:
    """Keep the common source/output lifecycle and zero status at one command owner."""

    source = tmp_path / "source.json"
    output = tmp_path / "output.json"
    source.write_text('{"title": "Template"}\n', encoding="utf-8")

    status = generated_exports.run_generated_dashboard_main(
        ("--source", str(source), "--output", str(output)),
        builder=lambda payload: {"sourceTitle": payload["title"], "generated": True},
        description="Build a test dashboard",
    )

    assert status == 0
    assert output.read_text(encoding="utf-8") == (
        '{\n  "sourceTitle": "Template",\n  "generated": true\n}\n'
    )


def test_generated_dashboard_cli_loads_declared_json_inputs_in_order(tmp_path: Path) -> None:
    """Load required and defaulted JSON inputs before creating a nested output path."""

    source = tmp_path / "source.json"
    inventory = tmp_path / "inventory.json"
    mapping = tmp_path / "mapping.json"
    output = tmp_path / "generated" / "output.json"
    source.write_text('{"title": "Template"}\n', encoding="utf-8")
    inventory.write_text('{"devices": ["sensor-1"]}\n', encoding="utf-8")
    mapping.write_text('{"sensor-1": "Block F"}\n', encoding="utf-8")

    generated_exports.run_generated_dashboard_cli(
        lambda source_payload, inventory_payload, mapping_payload: {
            "title": source_payload["title"],
            "devices": inventory_payload["devices"],
            "mapping": mapping_payload,
        },
        description="Build a multi-input dashboard",
        json_inputs=(
            generated_exports.GeneratedDashboardJsonInput("source"),
            generated_exports.GeneratedDashboardJsonInput(
                "telemetry_inventory",
                inventory,
            ),
            generated_exports.GeneratedDashboardJsonInput("mapping"),
        ),
        create_output_parents=True,
        argv=(
            "--source",
            str(source),
            "--mapping",
            str(mapping),
            "--output",
            str(output),
        ),
    )

    assert output.read_text(encoding="utf-8") == (
        "{\n"
        '  "title": "Template",\n'
        '  "devices": [\n'
        '    "sensor-1"\n'
        "  ],\n"
        '  "mapping": {\n'
        '    "sensor-1": "Block F"\n'
        "  }\n"
        "}\n"
    )


def test_generated_dashboard_cli_resolves_command_owned_builder_policy(tmp_path: Path) -> None:
    """Keep custom options and dynamic outputs inside the shared command lifecycle."""

    source = tmp_path / "source.json"
    output = tmp_path / "generated" / "metric.json"
    source.write_text('{"title": "Template"}\n', encoding="utf-8")

    def configure_parser(parser) -> None:
        parser.add_argument("--metric", choices=("soil", "co2"), required=True)

    def resolve_invocation(args):
        return generated_exports.GeneratedDashboardCliInvocation(
            output_path=output,
            builder_kwargs={"metric": args.metric},
        )

    generated_exports.run_generated_dashboard_cli(
        lambda payload, *, metric: {"sourceTitle": payload["title"], "metric": metric},
        description="Build a custom test dashboard",
        extension=generated_exports.GeneratedDashboardCliExtension(
            configure_parser=configure_parser,
            resolve_invocation=resolve_invocation,
        ),
        create_output_parents=True,
        argv=("--source", str(source), "--metric", "co2"),
    )

    assert output.read_text(encoding="utf-8") == (
        '{\n  "sourceTitle": "Template",\n  "metric": "co2"\n}\n'
    )


def test_generated_dashboard_writer_passes_domain_kwargs(tmp_path: Path) -> None:
    """Keep optional builder policy above the shared ordered JSON I/O lifecycle."""

    template = tmp_path / "template.json"
    inventory = tmp_path / "inventory.json"
    output = tmp_path / "generated" / "output.json"
    template.write_text('{"title": "Template"}\n', encoding="utf-8")
    inventory.write_text('{"devices": ["sensor-1"]}\n', encoding="utf-8")

    generated_exports.write_generated_dashboard_from_json(
        lambda source, devices, *, metric: {
            "title": source["title"],
            "devices": devices["devices"],
            "metric": metric,
        },
        (template, inventory),
        output_path=output,
        builder_kwargs={"metric": "soil"},
        create_output_parents=True,
    )

    assert output.read_text(encoding="utf-8") == (
        "{\n"
        '  "title": "Template",\n'
        '  "devices": [\n'
        '    "sensor-1"\n'
        "  ],\n"
        '  "metric": "soil"\n'
        "}\n"
    )


def test_generated_payload_builders_have_disjoint_public_surfaces() -> None:
    """Keep datasource adaptation separate from widget shell and layout construction."""

    assert set(datasource_payloads.__all__) == {
        "build_data_key",
        "configure_data_key_post_processing",
        "data_key_label",
        "retarget_datasource",
    }
    assert set(widget_shells.__all__) == {
        "TimeseriesWidgetParts",
        "clone_layout_cell",
        "clone_timeseries_widget_shell",
        "clone_widget_shell",
        "configure_timeseries_widget_settings",
        "stable_widget_id",
    }
    for name in datasource_payloads.__all__:
        assert name not in widget_shells.__dict__
    for name in widget_shells.__all__:
        assert name not in datasource_payloads.__dict__
    assert find_spec("sensors.thingsboard.thingsboard_datasource_helpers") is None


def test_generated_payload_builders_clone_templates_without_cross_mutation() -> None:
    """Preserve template payloads while applying datasource and widget placement policy."""

    data_key_template = {"name": "template", "label": "Template", "_hash": 7}
    data_key = datasource_payloads.build_data_key(
        data_key_template,
        key_name="temperature",
        label="Temperature",
        color="#1565c0",
        units="°C",
        decimals=2,
    )
    datasource_template = {"name": "Template", "dataKeys": [data_key_template]}
    datasource = datasource_payloads.retarget_datasource(
        datasource_template,
        name="ATMOS 41",
        device_id="device-1",
        data_keys=[data_key],
        prefix_data_key_labels=True,
    )
    widget_template = {
        "config": {
            "settings": {
                "legendConfig": {"showAvg": True},
                "yAxis": {"label": "Template"},
            }
        }
    }
    widget_id = widget_shells.stable_widget_id("temperature")
    parts = widget_shells.clone_timeseries_widget_shell(
        widget_template,
        widget_id=widget_id,
        widget_size=(12, 8),
        y_axis_label="Temperature",
        row=3,
        col=4,
    )

    assert data_key == {
        "name": "temperature",
        "label": "Temperature",
        "color": "#1565c0",
        "units": "°C",
        "decimals": 2,
    }
    assert datasource["dataKeys"][0]["label"] == "ATMOS 41: Temperature"
    assert datasource["deviceId"] == "device-1"
    assert parts.widget["id"] == widget_id
    assert parts.widget["sizeX"] == 12
    assert parts.widget["sizeY"] == 8
    assert parts.widget["row"] == 3
    assert parts.widget["col"] == 4
    assert parts.config["settings"]["yAxis"]["label"] == "Temperature"
    assert data_key_template == {"name": "template", "label": "Template", "_hash": 7}
    assert datasource_template == {"name": "Template", "dataKeys": [data_key_template]}
    assert widget_template["config"]["settings"]["yAxis"]["label"] == "Template"


def test_data_key_post_processing_keeps_the_flag_and_script_body_aligned() -> None:
    """Enable an explicit script and remove stale cloned policy for direct reads."""

    data_key = {"usePostProcessing": False, "postFuncBody": "stale template script"}

    datasource_payloads.configure_data_key_post_processing(
        data_key,
        "return Number(value);",
    )

    assert data_key == {
        "usePostProcessing": True,
        "postFuncBody": "return Number(value);",
    }

    datasource_payloads.configure_data_key_post_processing(data_key, None)

    assert data_key == {"usePostProcessing": False}


def test_dashboard_generators_share_the_data_key_post_processing_owner() -> None:
    """Keep optional-script state mutation out of individual dashboard generators."""

    generator_paths = (
        Path("sensors/dashboard/purpleair/dashboard_generation.py"),
        Path("sensors/dashboard/thingsboard/gdd_dashboard_series.py"),
        Path("sensors/dashboard/thingsboard/weather_station_dashboard_widgets.py"),
    )
    for path in generator_paths:
        source = path.read_text(encoding="utf-8")
        assert "configure_data_key_post_processing(" in source
        assert '["usePostProcessing"] =' not in source
        assert '["postFuncBody"] =' not in source


def test_dashboard_readers_tolerate_missing_data_while_templates_fail_explicitly() -> None:
    """Layout reuse may fall back, but generated templates require complete payloads."""

    dashboard = {
        "configuration": {
            "widgets": {
                "widget-a": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {"title": "Template"},
                }
            },
            "states": {"default": {"layouts": {"main": {"widgets": {}}}}},
        }
    }

    layout_source = dashboard_readers.dashboard_layout_source(
        dashboard,
        default_size=(24, 5),
    )
    assert layout_source.main_layout == {"widgets": {}}
    assert layout_source.widgets == dashboard["configuration"]["widgets"]
    assert layout_source.layout_cells == {}
    assert layout_source.titles_by_widget_id == {"widget-a": "Template"}
    assert layout_source.widget_ids_by_title == {"Template": "widget-a"}
    assert layout_source.layout_cells_by_title == {}
    assert layout_source.widget_size == (8, 5)

    empty_layout_source = dashboard_readers.dashboard_layout_source(
        None,
        default_size=(24, 5),
    )
    assert empty_layout_source.main_layout is None
    assert empty_layout_source.widgets == {}
    assert empty_layout_source.layout_cells == {}
    assert empty_layout_source.widget_size == (24, 5)

    with pytest.raises(ValueError, match="Template dashboard has no widgets"):
        template_payloads.first_widget_payload({})


def test_template_widget_datasources_share_strict_shape_validation() -> None:
    """Expose one strict datasource-list decoder to generated dashboards."""
    datasources = [{"deviceId": "device-a"}]
    widget = {"config": {"datasources": datasources}}

    assert template_payloads.widget_datasources(widget) is datasources
    assert template_payloads.first_datasource(widget) is datasources[0]

    with pytest.raises(ValueError, match="Template widget config is missing"):
        template_payloads.widget_datasources({})


def test_chart_template_selection_stays_with_strict_template_extraction() -> None:
    """Select the first matching data-bearing chart and its exact layout fragments."""
    configuration = {
        "widgets": {
            "control": {"typeFullFqn": "system.control", "config": {"datasources": []}},
            "chart": {
                "typeFullFqn": "system.line_chart",
                "config": {
                    "datasources": [
                        {
                            "deviceId": "device-a",
                            "dataKeys": [{"name": "temperature", "label": "Temperature"}],
                        }
                    ]
                },
            },
        },
        "states": {"default": {"layouts": {"main": {"widgets": {"chart": {"row": 1}}}}}},
    }

    parts = dashboard_templates.chart_widget_template_parts(
        configuration,
        type_full_fqn="system.line_chart",
    )

    assert parts.widget is configuration["widgets"]["chart"]
    assert parts.layout == {"row": 1}
    assert parts.datasource["deviceId"] == "device-a"
    assert parts.datakey == {"name": "temperature", "label": "Temperature"}
    with pytest.raises(ValueError, match="system.bar_chart"):
        dashboard_templates.chart_widget_template_parts(
            configuration,
            type_full_fqn="system.bar_chart",
        )
