"""Regression coverage for package-only dashboard coordinate commands."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


DASHBOARD_COORDINATE_MODULES = ("sensors.inventory.compare_sensor_locations",)


def test_dashboard_coordinate_modules_do_not_restore_direct_execution_bootstraps() -> None:
    """Keep dashboard coordinate commands on package imports without path mutation."""

    assert find_spec("sensors.dashboard.direct_script_bootstrap") is None
    assert find_spec("sensors.dashboard.update_csv_locations") is None

    for module_name in DASHBOARD_COORDINATE_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "__package__" not in source
        assert "sys.path" not in source
