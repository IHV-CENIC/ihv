"""Select composite chart templates for generated ThingsBoard dashboards.

Generated dashboard builders use this owner when a widget, layout cell,
datasource, and telemetry data key must be selected as one chart template.
Strict traversal of individual required payload sections lives in
:mod:`sensors.dashboard.thingsboard.thingsboard_template_payloads`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.dashboard.thingsboard import thingsboard_template_payloads as template_payloads
from common.io.json_helpers import required_json_container as _required_json_container


@dataclass(frozen=True)
class ChartWidgetTemplateParts:
    """Template sections required to render generated chart widgets.

    Attributes:
        widget: Widget payload to clone for each generated chart.
        layout: Layout-cell payload associated with the template widget.
        datasource: First datasource payload from the template widget.
        datakey: First data-key payload from the template datasource.
    """

    widget: dict[str, Any]
    layout: dict[str, Any]
    datasource: dict[str, Any]
    datakey: dict[str, Any]


def chart_widget_template_parts(
    configuration: dict[str, Any],
    *,
    type_full_fqn: str | None = None,
) -> ChartWidgetTemplateParts:
    """Return the first chart widget, layout cell, datasource, and data key.

    Generated dashboard scripts use these four payloads together when cloning a
    ThingsBoard chart template into many concrete widgets. Widgets without a
    datasource, such as dashboard controls, are skipped. Callers that require a
    particular ThingsBoard widget implementation can restrict selection by its
    full FQN.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to inspect.
        type_full_fqn: Optional exact ``typeFullFqn`` value required on the selected
            widget.

    Returns:
        The first chart widget and its associated layout, datasource, and data key.

    Raises:
        ValueError: If the template dashboard does not expose the required widget,
            layout, datasource, or data-key payload.
    """
    widgets = _required_json_container(
        configuration.get("widgets"),
        "widgets",
        dict,
        error_message="Template dashboard has no widgets",
    )
    for widget_id, widget in widgets.items():
        if not isinstance(widget, dict) or (
            type_full_fqn is not None and widget.get("typeFullFqn") != type_full_fqn
        ):
            continue
        try:
            datasource = template_payloads.first_datasource(widget)
            datakey = template_payloads.first_datakey(datasource)
        except ValueError:
            continue
        return ChartWidgetTemplateParts(
            widget=widget,
            layout=template_payloads.first_layout_payload(configuration, widget_id),
            datasource=datasource,
            datakey=datakey,
        )
    required_type = f" with type {type_full_fqn!r}" if type_full_fqn is not None else ""
    raise ValueError(f"Template dashboard has no chart widget{required_type} with a data key")


__all__ = [
    "ChartWidgetTemplateParts",
    "chart_widget_template_parts",
]
