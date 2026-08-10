"""Own deterministic composition of generated ThingsBoard dashboard exports.

Dashboard builders use this module to select a chart template, remove live-server identity
fields, apply shared metadata, and replace widget/layout maps without duplicating export-shape
logic.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_templates import (
    first_datakey,
    first_datasource,
    first_layout_payload,
    required_mapping,
)


_SERVER_ASSIGNED_DASHBOARD_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "customerId",
    "externalId",
    "id",
    "publicCustomerId",
    "tenantId",
    "version",
}


@dataclass(frozen=True)
class DashboardLayoutSections:
    """Mutable layout sections required when rewriting a generated dashboard export.

    Attributes:
        default_state: The dashboard's ``configuration.states.default`` object.
        main_layout: The default state's ``layouts.main`` object.
    """

    default_state: dict[str, Any]
    main_layout: dict[str, Any]


@dataclass(frozen=True)
class GeneratedDashboardExport:
    """Generated dashboard payload plus its mutable configuration sections.

    Attributes:
        dashboard: Deep-copied dashboard export payload being rewritten.
        configuration: The dashboard's object-shaped ``configuration`` payload.
        layout_sections: Mutable default-state and main-layout sections.
    """

    dashboard: dict[str, Any]
    configuration: dict[str, Any]
    layout_sections: DashboardLayoutSections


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
    widgets = required_mapping(
        configuration,
        "widgets",
        "Template dashboard has no widgets",
    )
    for widget_id, widget in widgets.items():
        if not isinstance(widget, dict) or (
            type_full_fqn is not None and widget.get("typeFullFqn") != type_full_fqn
        ):
            continue
        try:
            datasource = first_datasource(widget)
            datakey = first_datakey(datasource)
        except ValueError:
            continue
        return ChartWidgetTemplateParts(
            widget=widget,
            layout=first_layout_payload(configuration, widget_id),
            datasource=datasource,
            datakey=datakey,
        )
    required_type = f" with type {type_full_fqn!r}" if type_full_fqn is not None else ""
    raise ValueError(f"Template dashboard has no chart widget{required_type} with a data key")


def dashboard_layout_sections(
    configuration: dict[str, Any],
    *,
    error_prefix: str,
) -> DashboardLayoutSections:
    """Return required default-state and main-layout sections from a configuration.

    Generated dashboard scripts use this when replacing the widget map and main layout
    after cloning a ThingsBoard template export.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to inspect.
        error_prefix: Prefix used in caller-facing ``ValueError`` messages.

    Returns:
        The mutable default-state and main-layout objects from ``configuration``.

    Raises:
        ValueError: If any required state or layout section is missing or not object-shaped.
    """
    states = required_mapping(
        configuration,
        "states",
        f"{error_prefix} states are missing",
    )
    default_state = required_mapping(
        states,
        "default",
        f"{error_prefix} default state is missing",
    )
    layouts = required_mapping(
        default_state,
        "layouts",
        f"{error_prefix} layouts are missing",
    )
    main_layout = required_mapping(
        layouts,
        "main",
        f"{error_prefix} main layout is missing",
    )
    return DashboardLayoutSections(default_state=default_state, main_layout=main_layout)


def configure_generated_dashboard(
    configuration: dict[str, Any],
    *,
    state_name: str,
    description: str,
    error_prefix: str,
    show_entities_select: bool | None = None,
) -> DashboardLayoutSections:
    """Apply shared generated-dashboard metadata and return mutable layout sections.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to mutate.
        state_name: Name to write into ``configuration.states.default``.
        description: Description to write into the generated dashboard configuration.
        error_prefix: Prefix used in caller-facing ``ValueError`` messages.
        show_entities_select: Optional value for ``settings.showEntitiesSelect`` when the
            settings object exists.

    Returns:
        The mutable default-state and main-layout objects from ``configuration``.

    Raises:
        ValueError: If any required state or layout section is missing or not object-shaped.
    """
    configuration["description"] = description
    settings = configuration.get("settings")
    if show_entities_select is not None and isinstance(settings, dict):
        settings["showEntitiesSelect"] = show_entities_select

    layout_sections = dashboard_layout_sections(configuration, error_prefix=error_prefix)
    layout_sections.default_state["name"] = state_name
    return layout_sections


def prepare_generated_dashboard_export(
    template: dict[str, Any],
    *,
    title: str,
    description: str,
    error_prefix: str,
    show_entities_select: bool | None = None,
) -> GeneratedDashboardExport:
    """Clone and normalize a dashboard template for deterministic generation.

    The returned create payload excludes server-assigned identity and ownership
    fields while retaining repository-controlled extensions from the source export.
    Standard optional create fields are normalized so every builder emits the same
    payload shape.

    Args:
        template: Dashboard export to deep-copy before mutation.
        title: Generated dashboard title and name to write.
        description: Description to write into the generated dashboard configuration.
        error_prefix: Prefix used in caller-facing ``ValueError`` messages.
        show_entities_select: Optional value for ``settings.showEntitiesSelect`` when the
            settings object exists.

    Returns:
        The cloned dashboard, its configuration object, and mutable layout sections.

    Raises:
        ValueError: If the cloned dashboard does not contain an object-shaped
            ``configuration`` payload, or if required layout sections are missing.
    """
    dashboard = copy.deepcopy(template)
    dashboard["title"] = title
    dashboard["name"] = title
    dashboard["image"] = None
    dashboard["mobileHide"] = False
    dashboard["mobileOrder"] = None
    dashboard["resources"] = None
    for field in _SERVER_ASSIGNED_DASHBOARD_FIELDS:
        dashboard.pop(field, None)
    configuration = required_mapping(
        dashboard,
        "configuration",
        "Generated dashboard configuration is missing",
    )
    layout_sections = configure_generated_dashboard(
        configuration,
        state_name=title,
        description=description,
        error_prefix=error_prefix,
        show_entities_select=show_entities_select,
    )
    return GeneratedDashboardExport(
        dashboard=dashboard,
        configuration=configuration,
        layout_sections=layout_sections,
    )


def replace_generated_dashboard_widgets(
    configuration: dict[str, Any],
    layout_sections: DashboardLayoutSections,
    *,
    widgets: dict[str, Any],
    layout_widgets: dict[str, Any],
) -> None:
    """Replace the generated dashboard widget and layout-widget maps.

    Generated dashboard scripts build a fresh ``configuration.widgets`` map and a
    matching ``configuration.states.default.layouts.main.widgets`` map. Keeping this
    replacement in one helper makes the shared mutation point explicit.

    Args:
        configuration: Generated dashboard configuration object to mutate.
        layout_sections: Mutable layout sections returned by
            :func:`configure_generated_dashboard`.
        widgets: Widget payloads keyed by widget ID.
        layout_widgets: Main-layout cell payloads keyed by widget ID.

    Returns:
        ``None``. The configuration and main layout are updated in place.
    """
    configuration["widgets"] = widgets
    layout_sections.main_layout["widgets"] = layout_widgets
