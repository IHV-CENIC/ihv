"""Keep the ThingsBoard package independent of the dashboard generators."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_thingsboard_modules_do_not_import_dashboard_generators() -> None:
    """Dashboard generators depend on the ThingsBoard package, never the reverse."""
    assert forbidden_imports(["sensors/thingsboard"], "sensors.dashboard") == {}
