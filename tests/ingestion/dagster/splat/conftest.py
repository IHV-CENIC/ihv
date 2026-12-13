"""Keep the Splat workflow tests off the live PostGIS sensor reference."""

import pytest


@pytest.fixture(autouse=True)
def no_live_sensor_reference(monkeypatch):
    """Give the reconstruction step an unreadable sensor reference unless a test sets one."""
    from ingestion.dagster.splat import assets

    def unavailable():
        raise RuntimeError("the tests have no live PostGIS sensor reference")

    monkeypatch.setattr(assets, "load_postgis_reference", unavailable)
