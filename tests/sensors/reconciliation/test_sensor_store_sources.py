"""Shared ThingsBoard source-index regressions."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.reconciliation import sensor_store_sources
from sensors.reconciliation.sensor_store_sources import ThingsBoardSourceIndex


REPO_ROOT = Path(__file__).resolve().parents[3]

RECONCILERS = (
    "sensors/reconciliation/classify_sensor_store_payload_mismatches.py",
    "sensors/reconciliation/sensor_store_parity.py",
    "sensors/reconciliation/reconcile_postgres_payload_fields.py",
    "sensors/reconciliation/reconcile_sensor_store_parity.py",
    "sensors/reconciliation/reconcile_thingsboard_only_frames.py",
    "sensors/reconciliation/reconcile_thingsboard_payload_fields.py",
)


def _index(monkeypatch: pytest.MonkeyPatch, devices: list[dict[str, str]]):
    """Build one source index over a fixed device inventory."""
    monkeypatch.setattr(sensor_store_sources, "read_thingsboard_devices", lambda _c: devices)
    return ThingsBoardSourceIndex.from_connection(object())


def test_source_index_matches_on_dev_eui_before_name(monkeypatch) -> None:
    """Prefer the DevEUI match so a renamed device still resolves to its own record."""
    index = _index(
        monkeypatch,
        [
            {"id": "tb-1", "name": "old-name", "dev_eui": "AA01"},
            {"id": "tb-2", "name": "dev-0", "dev_eui": "BB02"},
        ],
    )

    matched = index.match(dev_eui="aa01", device_name="dev-0")

    assert matched["id"] == "tb-1"


def test_source_index_falls_back_to_the_device_name(monkeypatch) -> None:
    """Match by name for a device whose DevEUI attribute was never recorded."""
    index = _index(monkeypatch, [{"id": "tb-3", "name": "dev-0"}])

    assert index.by_eui == {}
    assert index.match(dev_eui="aa01", device_name="dev-0")["id"] == "tb-3"


def test_source_index_names_the_device_it_cannot_match(monkeypatch) -> None:
    """Name the parity device when neither index holds it."""
    index = _index(monkeypatch, [{"id": "tb-4", "name": "other", "dev_eui": "FFFF"}])

    with pytest.raises(ValueError, match="ThingsBoard source is missing for dev-0"):
        index.match(dev_eui="aa01", device_name="dev-0")


def test_source_index_reports_a_miss_without_failing(monkeypatch) -> None:
    """Let an audit record a device with no ThingsBoard source instead of stopping."""
    index = _index(monkeypatch, [{"id": "tb-1", "name": "dev-0", "dev_eui": "AA01"}])

    assert index.find(dev_eui="aa01", device_name="other")["id"] == "tb-1"
    assert index.find(dev_eui="ffff", device_name="dev-0")["id"] == "tb-1"
    assert index.find(dev_eui="ffff", device_name="missing") is None


def test_reconcilers_share_one_source_index_owner() -> None:
    """Keep every sensor-store reconciler off a private device index."""
    for relative_path in RECONCILERS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "ThingsBoardSourceIndex" in source
        assert "by_eui" not in source
        assert "by_name" not in source
        assert "ThingsBoard source is missing for" not in source
        assert "read_thingsboard_devices" not in source
        assert "key = 'f_cnt'" not in source
