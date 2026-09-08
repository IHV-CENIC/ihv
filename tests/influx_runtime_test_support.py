"""Isolate the watchdog fixture shared by bridge and metadata tests."""

import importlib

import pytest


@pytest.fixture
def watchdog(monkeypatch):
    """Load the package watchdog with isolated token and reporting lists."""
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
    module = importlib.import_module("dashboard.influxdb.runtime.watchdog")
    monkeypatch.setattr(module, "problems", [])
    monkeypatch.setattr(module, "notes", [])
    return module
