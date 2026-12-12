"""Keep the production ThingsBoard modules independent of the ChirpStack package."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_thingsboard_modules_do_not_import_chirpstack() -> None:
    """ChirpStack code can call ThingsBoard, not the reverse. Diagnostics are exempt."""
    found = forbidden_imports(["sensors/thingsboard"], "sensors.chirpstack")
    offenders = {path: names for path, names in found.items() if "/diagnostics/" not in path}
    assert offenders == {}
