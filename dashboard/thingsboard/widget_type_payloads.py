"""Build tenant widget-type payloads from domain-owned typed definitions.

GDD widget modules retain renderer assets, default configuration, identity, and search tags.
This module owns the shared ThingsBoard descriptor envelope and compact default-config JSON
encoding without importing authentication or persistence dependencies.
"""

from __future__ import annotations

from collections.abc import Callable as _Callable
from dataclasses import dataclass as _dataclass
import json as _json
from typing import Any as _Any, Literal as _Literal


@_dataclass(frozen=True)
class WidgetTypeDefinition:
    """Define the domain-owned fields of one tenant widget type.

    Attributes:
        fqn: Stable tenant widget fully qualified name without the ``tenant.`` prefix.
        name: Human-readable widget type name.
        description: Operator-facing widget type description.
        descriptor_type: ThingsBoard descriptor category.
        size_x: Default grid width.
        size_y: Default grid height.
        template_html: Widget HTML template.
        template_css: Widget stylesheet.
        controller_script: Widget controller JavaScript.
        default_config_factory: Side-effect-free builder for a detached default configuration.
        tags: Search tags attached to the tenant widget type.
    """

    fqn: str
    name: str
    description: str
    descriptor_type: _Literal["static", "timeseries"]
    size_x: int
    size_y: int
    template_html: str
    template_css: str
    controller_script: str
    default_config_factory: _Callable[[], dict[str, _Any]]
    tags: tuple[str, ...]


def build_widget_type_payload(definition: WidgetTypeDefinition) -> dict[str, _Any]:
    """Serialize one domain definition into the standard ThingsBoard payload.

    Args:
        definition: Widget identity, renderer assets, defaults, and search tags.

    Returns:
        Complete tenant widget-type payload with fixed schema, resource, and SCADA policy.
    """

    return {
        "fqn": definition.fqn,
        "name": definition.name,
        "deprecated": False,
        "description": definition.description,
        "descriptor": {
            "type": definition.descriptor_type,
            "sizeX": definition.size_x,
            "sizeY": definition.size_y,
            "resources": [],
            "templateHtml": definition.template_html,
            "templateCss": definition.template_css,
            "controllerScript": definition.controller_script,
            "settingsSchema": "{}",
            "dataKeySettingsSchema": "{}",
            "defaultConfig": _json.dumps(
                definition.default_config_factory(),
                separators=(",", ":"),
            ),
        },
        "scada": False,
        "tags": list(definition.tags),
    }


__all__ = ["WidgetTypeDefinition", "build_widget_type_payload"]
