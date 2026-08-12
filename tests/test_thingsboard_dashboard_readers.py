"""Regression coverage for ThingsBoard dashboard reader and template boundaries."""

from __future__ import annotations

from importlib.util import find_spec

import pytest

from dashboard.thingsboard import thingsboard_dashboard_helpers as dashboard_readers
from dashboard.thingsboard import thingsboard_dashboard_templates as dashboard_templates
from dashboard.thingsboard import thingsboard_template_payloads as template_payloads
from dashboard.thingsboard import (
    thingsboard_generated_dashboard_export as generated_exports,
)


def test_dashboard_readers_and_template_extractors_have_direct_public_surfaces() -> None:
    """Existing-layout readers must not retain strict generated-template traversal."""

    assert set(dashboard_readers.__all__) == {
        "DEFAULT_WIDGET_SIZE",
        "dashboard_widgets",
        "main_layout_from_dashboard",
        "main_layout_widgets",
        "preferred_widget_size",
        "preferred_widget_size_or_default",
        "widget_size_from_payload",
        "widget_titles_by_id",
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
        "required_mapping",
        "widget_datasources",
    }
    assert set(generated_exports.__all__) == {
        "DashboardLayoutSections",
        "GeneratedDashboardExport",
        "prepare_generated_dashboard_export",
        "replace_generated_dashboard_widgets",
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
    assert find_spec("dashboard.thingsboard.thingsboard_generated_dashboard_helpers") is None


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

    assert dashboard_readers.widget_titles_by_id(dashboard) == {"widget-a": "Template"}
    assert dashboard_readers.preferred_widget_size(dashboard) == (8, 5)
    assert dashboard_readers.main_layout_widgets(None) == {}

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
