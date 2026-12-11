"""Keep sensor-store reconciliation independent of the ChirpStack package."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_reconciliation_does_not_import_chirpstack() -> None:
    """Reconciliation compares ThingsBoard with PostgreSQL and needs no ChirpStack code."""
    assert forbidden_imports(["sensors/reconciliation"], "sensors.chirpstack") == {}
