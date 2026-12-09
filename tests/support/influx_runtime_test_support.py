"""Isolate the watchdog fixture and the image import path shared by runtime tests."""

import importlib
from pathlib import Path

import pytest

IMAGE_SOURCES = (
    Path(__file__).resolve().parents[2] / "sensors/influxdb/runtime/image-sources.list"
)


def prepend_image_source_dirs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put each directory that the runtime image copies into ``/app`` on the import path.

    Args:
        monkeypatch: Fixture that restores ``sys.path`` after the test.
    """
    sources = IMAGE_SOURCES.read_text().split()
    root = IMAGE_SOURCES.parents[3]
    for source in sources:
        if source.endswith(".py"):
            monkeypatch.syspath_prepend(str((root / source).parent))


@pytest.fixture
def watchdog(monkeypatch):
    """Load the package watchdog with isolated token and reporting lists."""
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
    module = importlib.import_module("sensors.influxdb.runtime.watchdog")
    monkeypatch.setattr(module, "problems", [])
    monkeypatch.setattr(module, "notes", [])
    return module
