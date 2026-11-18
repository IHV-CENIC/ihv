"""Normalize, build, and write generated ThingsBoard dashboard export payloads.

Dashboard builders use this owner to remove live-server identity fields, apply shared metadata,
and replace widget/layout maps. Generator commands reuse its ordered object-JSON loading and
canonical export writing while retaining optional-path and builder policy locally. Strict
chart-template extraction remains in ``thingsboard_dashboard_templates``.
"""

from __future__ import annotations

import argparse
import copy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object,
    required_json_container as _required_json_container,
    write_json,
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
class GeneratedDashboardJsonInput:
    """Describe one object-shaped JSON input to a generated-dashboard command.

    Attributes:
        name: Python parameter name and long-option stem. Underscores become hyphens in the
            command-line option.
        default_path: Optional default JSON path. Inputs without a default are required.
    """

    name: str
    default_path: Path | None = None


@dataclass(frozen=True)
class GeneratedDashboardCliInvocation:
    """Resolved output and builder policy for one generated-dashboard command.

    Attributes:
        output_path: Destination for the generated dashboard export.
        builder_kwargs: Optional domain arguments supplied to the dashboard builder.
    """

    output_path: Path
    builder_kwargs: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class GeneratedDashboardCliExtension:
    """Keep command-specific parsing and resolution inside a shared CLI lifecycle.

    Attributes:
        configure_parser: Callback that registers command-specific options after the declared
            object-JSON inputs.
        resolve_invocation: Callback that resolves the output path and builder keyword
            arguments from parsed command options.
    """

    configure_parser: Callable[[argparse.ArgumentParser], None]
    resolve_invocation: Callable[[argparse.Namespace], GeneratedDashboardCliInvocation]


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


def write_generated_dashboard_from_json(
    builder: Callable[..., dict[str, Any]],
    input_paths: Sequence[Path],
    *,
    output_path: Path,
    builder_kwargs: Mapping[str, Any] | None = None,
    create_output_parents: bool = False,
) -> None:
    """Load ordered JSON inputs, build a dashboard, and write its canonical export.

    Args:
        builder: Pure dashboard builder accepting the loaded objects in ``input_paths`` order.
        input_paths: Object-shaped JSON documents supplied as positional builder arguments.
        output_path: Destination for the generated dashboard export.
        builder_kwargs: Optional domain arguments supplied to ``builder`` after JSON loading.
        create_output_parents: Create missing output parent directories when ``True``.

    Returns:
        ``None``. The generated dashboard is written to ``output_path``.

    Raises:
        OSError: If an input cannot be read or the output cannot be written.
        ValueError: If an input is not object-shaped or the builder rejects its contract.
        TypeError: If the generated dashboard is not JSON serializable.
    """

    sources = [load_json_object(path) for path in input_paths]
    generated = builder(*sources, **dict(builder_kwargs or {}))
    write_json(
        output_path,
        generated,
        create_parents=create_output_parents,
    )


def run_generated_dashboard_cli(
    builder: Callable[..., dict[str, Any]],
    *,
    description: str | None,
    json_inputs: Sequence[GeneratedDashboardJsonInput] | None = None,
    extension: GeneratedDashboardCliExtension | None = None,
    create_output_parents: bool = False,
    argv: Sequence[str] | None = None,
) -> None:
    """Read, build, and write one generated ThingsBoard dashboard.

    Args:
        builder: Pure dashboard builder accepting the loaded JSON objects in declared order.
        description: Command description presented by ``argparse``.
        json_inputs: Ordered input declarations. The default is one required ``--source``.
        extension: Optional command-owned parser and invocation policy. When omitted, the
            shared lifecycle registers a required ``--output`` option and supplies no builder
            keyword arguments.
        create_output_parents: Create missing output parent directories when ``True``.
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        ``None``. The generated dashboard is written to ``--output``.

    Raises:
        OSError: If an input cannot be read or the output cannot be written.
        ValueError: If an input does not contain object-shaped JSON or the builder rejects its
            dashboard contract.
        TypeError: If the generated dashboard is not JSON serializable.
    """

    parser = argparse.ArgumentParser(description=description)
    resolved_inputs = tuple(json_inputs or (GeneratedDashboardJsonInput("source"),))
    for json_input in resolved_inputs:
        parser.add_argument(
            f"--{json_input.name.replace('_', '-')}",
            dest=json_input.name,
            type=Path,
            default=json_input.default_path,
            required=json_input.default_path is None,
        )
    if extension is None:
        parser.add_argument("--output", type=Path, required=True)
    else:
        extension.configure_parser(parser)
    args = parser.parse_args(argv)
    invocation = (
        extension.resolve_invocation(args)
        if extension is not None
        else GeneratedDashboardCliInvocation(output_path=args.output)
    )
    write_generated_dashboard_from_json(
        builder,
        [getattr(args, item.name) for item in resolved_inputs],
        output_path=invocation.output_path,
        builder_kwargs=invocation.builder_kwargs,
        create_output_parents=create_output_parents,
    )


def run_generated_dashboard_main(
    argv: Sequence[str] | None = None,
    *,
    builder: Callable[..., dict[str, Any]],
    description: str | None,
    json_inputs: Sequence[GeneratedDashboardJsonInput] | None = None,
    extension: GeneratedDashboardCliExtension | None = None,
    create_output_parents: bool = False,
) -> int:
    """Run a generated-dashboard command and return its successful process status.

    This adapter lets command modules bind their static builder and argument policy with
    :class:`functools.partial` instead of repeating behavior-free ``main`` wrappers.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.
        builder: Pure dashboard builder accepting the loaded JSON objects in declared order.
        description: Command description presented by ``argparse``.
        json_inputs: Ordered input declarations. The default is one required ``--source``.
        extension: Optional command-owned parser and invocation policy.
        create_output_parents: Create missing output parent directories when ``True``.

    Returns:
        Zero after the generated dashboard is written successfully.

    Raises:
        OSError: If an input cannot be read or the output cannot be written.
        ValueError: If an input does not contain object-shaped JSON or the builder rejects its
            dashboard contract.
        TypeError: If the generated dashboard is not JSON serializable.
    """

    run_generated_dashboard_cli(
        builder,
        description=description,
        json_inputs=json_inputs,
        extension=extension,
        create_output_parents=create_output_parents,
        argv=argv,
    )
    return 0


def _dashboard_layout_sections(
    configuration: dict[str, Any],
    *,
    error_prefix: str,
) -> DashboardLayoutSections:
    """Return required default-state and main-layout sections from a configuration.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to inspect.
        error_prefix: Prefix used in caller-facing ``ValueError`` messages.

    Returns:
        The mutable default-state and main-layout objects from ``configuration``.

    Raises:
        ValueError: If any required state or layout section is missing or not object-shaped.
    """
    states = _required_json_container(
        configuration.get("states"),
        "states",
        dict,
        error_message=f"{error_prefix} states are missing",
    )
    default_state = _required_json_container(
        states.get("default"),
        "default",
        dict,
        error_message=f"{error_prefix} default state is missing",
    )
    layouts = _required_json_container(
        default_state.get("layouts"),
        "layouts",
        dict,
        error_message=f"{error_prefix} layouts are missing",
    )
    main_layout = _required_json_container(
        layouts.get("main"),
        "main",
        dict,
        error_message=f"{error_prefix} main layout is missing",
    )
    return DashboardLayoutSections(default_state=default_state, main_layout=main_layout)


def _configure_generated_dashboard(
    configuration: dict[str, Any],
    *,
    state_name: str,
    description: str,
    error_prefix: str,
    show_entities_select: bool | None = None,
) -> DashboardLayoutSections:
    """Apply shared metadata and return the generated dashboard's layout sections.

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

    layout_sections = _dashboard_layout_sections(configuration, error_prefix=error_prefix)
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
    configuration = _required_json_container(
        dashboard.get("configuration"),
        "configuration",
        dict,
        error_message="Generated dashboard configuration is missing",
    )
    layout_sections = _configure_generated_dashboard(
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
            :func:`prepare_generated_dashboard_export`.
        widgets: Widget payloads keyed by widget ID.
        layout_widgets: Main-layout cell payloads keyed by widget ID.

    Returns:
        ``None``. The configuration and main layout are updated in place.
    """
    configuration["widgets"] = widgets
    layout_sections.main_layout["widgets"] = layout_widgets


__all__ = [
    "DashboardLayoutSections",
    "GeneratedDashboardCliExtension",
    "GeneratedDashboardCliInvocation",
    "GeneratedDashboardJsonInput",
    "GeneratedDashboardExport",
    "prepare_generated_dashboard_export",
    "replace_generated_dashboard_widgets",
    "run_generated_dashboard_cli",
    "run_generated_dashboard_main",
    "write_generated_dashboard_from_json",
]
