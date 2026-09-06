"""Shared ThingsBoard source-index and frame-counter-key regressions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from dashboard.chirpstack import sensor_store_sources
from dashboard.chirpstack.sensor_store_sources import (
    ThingsBoardSourceIndex,
    frame_counter_key_id,
)


REPO_ROOT = Path(__file__).resolve().parents[1]

RECONCILERS = (
    "dashboard/chirpstack/classify_sensor_store_payload_mismatches.py",
    "dashboard/chirpstack/sensor_store_parity.py",
    "dashboard/chirpstack/reconcile_postgres_payload_fields.py",
    "dashboard/chirpstack/reconcile_sensor_store_parity.py",
    "dashboard/chirpstack/reconcile_thingsboard_only_frames.py",
    "dashboard/chirpstack/reconcile_thingsboard_payload_fields.py",
)


class _Cursor:
    """Answer the frame-counter key query with a configured row."""

    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self.row = row
        self.query = ""

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str) -> None:
        """Record the executed query."""
        self.query = query

    def fetchone(self) -> tuple[Any, ...] | None:
        """Return the configured row."""
        return self.row


class _Connection:
    """Provide one recording cursor."""

    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self.cursor_instance = _Cursor(row)

    def cursor(self) -> _Cursor:
        """Return the shared recording cursor."""
        return self.cursor_instance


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


def test_frame_counter_key_id_reads_the_f_cnt_key() -> None:
    """Read the numeric key ID the frame reads join telemetry on."""
    connection = _Connection((42,))

    assert frame_counter_key_id(connection) == 42
    assert "key = 'f_cnt'" in connection.cursor_instance.query


def test_frame_counter_key_id_refuses_a_missing_key() -> None:
    """Stop when ThingsBoard has no frame-counter key to match on."""
    with pytest.raises(ValueError, match="no f_cnt telemetry key"):
        frame_counter_key_id(_Connection(None))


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
