"""Keep ``sensors/replay/`` above the stores it repairs, and keep the store cycle closed."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import forbidden_imports


@pytest.mark.parametrize("store", ["sensors/chirpstack", "sensors/influxdb"])
def test_stores_import_no_replay_module(store: str) -> None:
    """History repair reads and writes the stores, so the stores never import it back."""
    assert forbidden_imports([store], "sensors.replay") == {}


def test_influxdb_imports_no_chirpstack_module() -> None:
    """ChirpStack code can write to InfluxDB, but InfluxDB code never reads ChirpStack.

    The fleet backfill and the Dragino numeric rebuild read both stores, so they live in
    ``sensors/replay/``. That move ended the import cycle between the two store folders.
    """
    assert forbidden_imports(["sensors/influxdb"], "sensors.chirpstack") == {}
