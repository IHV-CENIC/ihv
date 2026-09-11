"""Regression coverage for package-only ThingsBoard command entrypoints."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


THINGSBOARD_MODULES_WITH_RETIRED_BOOTSTRAPS = (
    "sensors.dashboard.thingsboard.compare_thingsboard_dashboard_exports",
    "sensors.dashboard.thingsboard.replace_thingsboard_dashboard",
    "sensors.thingsboard.sync_thingsboard_device_blocks",
    "sensors.dashboard.thingsboard.thingsboard_export_dashboard",
    "sensors.dashboard.thingsboard.thingsboard_import_dashboard",
    "sensors.thingsboard.thingsboard_inventory",
    "sensors.thingsboard.thingsboard_telemetry_keys",
    "sensors.thingsboard.thingsboard_variable_inventory",
    "sensors.thingsboard.thingsboard_variable_summary",
    "sensors.thingsboard.thingsboard_variables",
)


def test_thingsboard_modules_do_not_restore_direct_execution_bootstrap() -> None:
    """Keep ThingsBoard modules on package imports without path-mutating fallback code."""

    assert find_spec("sensors.thingsboard.direct_script_bootstrap") is None

    for module_name in THINGSBOARD_MODULES_WITH_RETIRED_BOOTSTRAPS:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_repo_root" not in source
