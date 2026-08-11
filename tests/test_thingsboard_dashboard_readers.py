"""Regression coverage for ThingsBoard dashboard reader and template boundaries."""

from __future__ import annotations

import pytest

from dashboard.thingsboard import thingsboard_dashboard_helpers as dashboard_readers
from dashboard.thingsboard import thingsboard_dashboard_templates as dashboard_templates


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
        "first_datakey",
        "first_datasource",
        "first_layout_payload",
        "first_widget_payload",
        "required_mapping",
        "widget_datasources",
    }
    for name in dashboard_templates.__all__:
        assert name not in dashboard_readers.__dict__
    for name in dashboard_readers.__all__:
        assert name not in dashboard_templates.__dict__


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
        dashboard_templates.first_widget_payload({})


def test_template_widget_datasources_share_strict_shape_validation() -> None:
    """Expose one strict datasource-list decoder to generated dashboards."""
    datasources = [{"deviceId": "device-a"}]
    widget = {"config": {"datasources": datasources}}

    assert dashboard_templates.widget_datasources(widget) is datasources
    assert dashboard_templates.first_datasource(widget) is datasources[0]

    with pytest.raises(ValueError, match="Template widget config is missing"):
        dashboard_templates.widget_datasources({})
