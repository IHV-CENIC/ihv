"""Share the loader of the standalone public sensor export command across its tests."""

import importlib
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "sensors/sensor-exports"


@pytest.fixture
def exporter(monkeypatch):
    """Load the repository CLI with its local capture script."""
    monkeypatch.syspath_prepend(str(SCRIPT_DIR))
    return importlib.import_module("export_readings")
