"""Shared JSON IO helpers for ThingsBoard dashboard generators."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.json_helpers import load_json_object, load_json_object_if_exists, write_json


@dataclass(frozen=True)
class DashboardTemplateSources:
    """Object-shaped JSON inputs common to template-based dashboard generators."""

    template: dict[str, Any]
    telemetry_inventory: dict[str, Any]


@dataclass(frozen=True)
class DashboardGenerationSources(DashboardTemplateSources):
    """Object-shaped JSON inputs common to block-oriented dashboard generators."""

    mapping: dict[str, Any]


def load_dashboard_template_sources(
    *,
    template_path: Path,
    telemetry_inventory_path: Path,
) -> DashboardTemplateSources:
    """Load the standard template dashboard and telemetry inventory."""
    return DashboardTemplateSources(
        template=load_json_object(template_path),
        telemetry_inventory=load_json_object(telemetry_inventory_path),
    )


def load_dashboard_generation_sources(
    *,
    template_path: Path,
    telemetry_inventory_path: Path,
    mapping_path: Path,
) -> DashboardGenerationSources:
    """Load the standard template, telemetry inventory, and device-block map."""
    sources = load_dashboard_template_sources(
        template_path=template_path,
        telemetry_inventory_path=telemetry_inventory_path,
    )
    return DashboardGenerationSources(
        template=sources.template,
        telemetry_inventory=sources.telemetry_inventory,
        mapping=load_json_object(mapping_path),
    )


def load_optional_dashboard(
    explicit_path: Path | None,
    *,
    fallback_path: Path | None = None,
    missing_explicit_ok: bool = False,
) -> dict[str, Any] | None:
    """Load an optional dashboard export from an explicit path or existing fallback path."""
    if explicit_path is not None:
        if missing_explicit_ok:
            return load_json_object_if_exists(explicit_path)
        return load_json_object(explicit_path)
    if fallback_path is None:
        return None
    return load_json_object_if_exists(fallback_path)


def write_dashboard_export(output_path: Path, payload: dict[str, Any]) -> None:
    """Write a generated dashboard export using the repo's canonical JSON formatting."""
    write_json(output_path, payload, create_parents=True)
