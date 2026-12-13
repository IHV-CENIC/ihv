"""Keep the shared ChirpStack modules below the Milesight device folder."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_no_shared_chirpstack_module_imports_milesight() -> None:
    """Dragino, TEROS 22, and the recovery tools share the root modules with Milesight."""
    found = forbidden_imports(["sensors/chirpstack"], "sensors.chirpstack.milesight")
    offenders = {
        path: names
        for path, names in found.items()
        if not path.startswith("sensors/chirpstack/milesight/")
    }
    assert offenders == {}
