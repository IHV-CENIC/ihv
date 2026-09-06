"""Validate InfluxDB history reads, backfill windows, and backfill report merging."""

from __future__ import annotations

from datetime import datetime, timezone
import inspect
import json
from types import SimpleNamespace
from typing import Any, cast

import pytest

from map.sensor_ingestion import (
    backfill_influx as sensor_backfill,
    backfill_reports,
    backfill_windows,
    influx_history,
    influx_history_queries,
    merge_backfill_reports,
)
from map.sensor_ingestion.backfill_reports import merge_report_parts
from map.sensor_ingestion.influx_history import count_influx_uplinks, read_influx_window


def test_influx_window_merges_typed_payload_with_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Merge the typed payload fields with their uplink metadata in one window read."""

    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        common = {
            "time": "2026-08-20T06:01:02.123456789Z",
            "application_name": "SDI-12-LS",
            "device_name": "SDI-12-LS-US915-1",
            "dev_eui": "a8404111f05c5ef9",
        }
        if 'r._measurement == "device_uplink"' in query:
            for field, value in (("f_cnt", "9921"), ("rssi", "-91"), ("snr", "8.5")):
                yield {
                    **common,
                    "dr": "3",
                    "frequency": "902500000",
                    "f_port": "2",
                    "field": field,
                    "value": value,
                }
        else:
            yield {
                **common,
                "f_port": "2",
                "measurement": "device_frmpayload_data_BatV",
                "value": "3.42",
                "value_type": "float",
            }

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    uplinks = read_influx_window(
        base_url="https://influx.example",
        token="secret",
        org="IHV",
        bucket="ihv",
        start="2026-08-20T06:00:00Z",
        stop="2026-08-20T07:00:00Z",
    )

    assert len(uplinks) == 1
    assert uplinks[0].object == {"BatV": 3.42}
    assert uplinks[0].f_cnt == 9921
    assert uplinks[0].f_port == 2
    assert uplinks[0].rx_info == ({"rssi": -91, "snr": 8.5},)
    assert uplinks[0].sources == ("influxdb", "thingsboard_reconciled")


def test_influx_numeric_parsers_share_conversion_and_keep_typed_errors() -> None:
    """Reuse numeric conversion without weakening integer or float validation."""
    assert 'return float(value or "")' in inspect.getsource(influx_history._number)
    for parser in (influx_history._integer, influx_history._float):
        assert "_number(value, name)" in inspect.getsource(parser)
        with pytest.raises(ValueError, match="Influx field must be numeric"):
            parser("not-a-number", "field")

    assert influx_history._integer("42.0", "field") == 42
    with pytest.raises(ValueError, match="Influx field must be an exact integer"):
        influx_history._integer("nan", "field")
    with pytest.raises(ValueError, match="Influx field must be an exact integer"):
        influx_history._integer("2.5", "field")

    assert influx_history._float("2.5", "field") == 2.5
    with pytest.raises(ValueError, match="Influx field must be finite"):
        influx_history._float("inf", "field")


def test_influx_history_queries_have_one_direct_owner() -> None:
    """Keep Flux source construction separate from transport and row materialization."""
    metadata = influx_history_queries.metadata_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
        device_name='sensor "one"',
    )
    payload = influx_history_queries.payload_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
    )
    count = influx_history_queries.uplink_count_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
    )

    assert 'r.device_name == "sensor \\"one\\""' in metadata
    assert "f_port: r.f_port" in metadata
    assert influx_history_queries.PAYLOAD_MEASUREMENT_PREFIX in payload
    assert '|> unique(column: "identity")' in count
    assert not hasattr(influx_history, "_metadata_query")
    assert not hasattr(influx_history, "_payload_query")


def test_influx_window_preserves_fport_without_decoded_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep packet metadata actionable when the historical codec object is empty."""

    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        if 'r._measurement == "device_uplink"' not in query:
            return
        assert "f_port: r.f_port" in query
        yield {
            "time": "2026-08-20T08:00:44.630216Z",
            "application_name": "SE01-LS-2",
            "device_name": "SE01-LS-2",
            "dev_eui": "a84041d4915dcaab",
            "dr": "3",
            "frequency": "902500000",
            "f_port": "3",
            "field": "f_cnt",
            "value": "39339",
        }

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    uplinks = read_influx_window(
        base_url="https://influx.example",
        token="secret",
        org="IHV",
        bucket="ihv",
        start="2026-08-20T08:00:00Z",
        stop="2026-08-20T09:00:00Z",
    )

    assert len(uplinks) == 1
    assert uplinks[0].f_cnt == 39339
    assert uplinks[0].f_port == 3
    assert uplinks[0].object == {}


def test_influx_count_uses_one_grouped_source_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Count each uplink once by grouping the metadata fields into one value."""

    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        assert 'set: ["f_cnt", "rssi", "snr"]' in query
        assert (
            'strings.hasPrefix(v: r._measurement, prefix: "device_frmpayload_data_")' in query
        )
        assert '|> unique(column: "identity")' in query
        assert "|> group()" in query
        yield {"count": "42"}

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    assert (
        count_influx_uplinks(
            base_url="https://influx.example",
            token="secret",
            org="IHV",
            bucket="ihv",
            start="2026-08-20T06:00:00Z",
            stop="2026-08-20T07:00:00Z",
        )
        == 42
    )


def test_existing_backfill_windows_can_be_forced_through_metadata_refresh() -> None:
    """Count parity must not hide newly reconciled payload fields or FPort tags."""

    reuse = backfill_windows.reuse_existing_window
    assert reuse(42, 42, refresh_existing=False) is True
    assert reuse(42, 42, refresh_existing=True) is False
    assert reuse(41, 42, refresh_existing=False) is False
    assert not hasattr(sensor_backfill, "reuse_existing_window")


_WINDOW_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
_WINDOW_STOP = datetime(2026, 1, 2, tzinfo=timezone.utc)


def _uplink(decoded: bool) -> Any:
    """Return one window uplink whose only relevant field is its decoded payload."""

    return SimpleNamespace(object={"BatV": 3.4} if decoded else None)


class _WindowRepository:
    """Record window writes and answer the counts a backfill window verifies against."""

    def __init__(self, stats: list[tuple[int, int]]) -> None:
        self.stats = list(stats)
        self.written: list[list[Any]] = []

    def historical_window_stats(self, _start, _stop, *, device_name=None) -> tuple[int, int]:
        """Return the next queued row and decoded-payload counts."""

        return self.stats.pop(0)

    def write_uplinks(self, uplinks) -> None:
        """Record one atomic window write."""

        self.written.append(list(uplinks))


def _window_source(**overrides: Any) -> backfill_windows.InfluxWindowSource:
    """Return a deterministic Influx read scope for window tests."""

    values: dict[str, Any] = {
        "base_url": "https://influx.example.test",
        "token": "read-token",
        "org": "ihv",
        "bucket": "sensors",
        "device_name": None,
        "refresh_existing": False,
    }
    values.update(overrides)
    return backfill_windows.InfluxWindowSource(**values)


def _stub_window_reads(
    monkeypatch: pytest.MonkeyPatch,
    *,
    count: int | None = None,
    uplinks: list[Any] | None = None,
) -> list[str]:
    """Replace both Influx reads and return the call log they append to."""

    calls: list[str] = []

    def fake_count(**_kwargs: Any) -> int:
        calls.append("count")
        assert count is not None
        return count

    def fake_read(**_kwargs: Any) -> list[Any]:
        calls.append("read")
        assert uplinks is not None
        return uplinks

    monkeypatch.setattr(backfill_windows, "count_influx_uplinks", fake_count)
    monkeypatch.setattr(backfill_windows, "read_influx_window", fake_read)
    return calls


def test_count_matched_window_is_reused_without_rereading_or_rewriting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A window Postgres already holds in full costs one count query and no write."""

    repository = _WindowRepository([(42, 40)])
    calls = _stub_window_reads(monkeypatch, count=42)

    outcome = backfill_windows.backfill_window(
        _window_source(),
        start=_WINDOW_START,
        stop=_WINDOW_STOP,
        repository=cast(Any, repository),
    )

    assert calls == ["count"]
    assert repository.written == []
    assert (outcome.uplink_count, outcome.payload_count) == (42, 40)
    assert outcome.report["reused_existing_rows"] is True
    assert outcome.report["refreshed_existing_rows"] is False


def test_metadata_refresh_rereads_and_rewrites_a_count_matched_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--refresh-existing must reach Postgres even when the row count already agrees."""

    repository = _WindowRepository([(2, 1), (2, 2)])
    calls = _stub_window_reads(monkeypatch, count=2, uplinks=[_uplink(True), _uplink(True)])

    outcome = backfill_windows.backfill_window(
        _window_source(refresh_existing=True),
        start=_WINDOW_START,
        stop=_WINDOW_STOP,
        repository=cast(Any, repository),
    )

    assert calls == ["count", "read"]
    assert len(repository.written) == 1
    assert (outcome.uplink_count, outcome.payload_count) == (2, 2)
    assert outcome.report["reused_existing_rows"] is False
    assert outcome.report["refreshed_existing_rows"] is True


def test_dry_run_windows_count_decoded_payloads_without_touching_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a repository the window still reports how many uplinks decoded."""

    calls = _stub_window_reads(monkeypatch, uplinks=[_uplink(True), _uplink(False)])

    outcome = backfill_windows.backfill_window(
        _window_source(),
        start=_WINDOW_START,
        stop=_WINDOW_STOP,
        repository=None,
    )

    assert calls == ["read"]
    assert (outcome.uplink_count, outcome.payload_count) == (2, 1)


def test_source_disagreement_fails_the_window_instead_of_reporting_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A count query that disagrees with the read must not become a verified window."""

    repository = _WindowRepository([(5, 5)])
    _stub_window_reads(monkeypatch, count=5, uplinks=[_uplink(True)])

    with pytest.raises(ValueError, match="source count mismatch"):
        backfill_windows.backfill_window(
            _window_source(refresh_existing=True),
            start=_WINDOW_START,
            stop=_WINDOW_STOP,
            repository=cast(Any, repository),
        )


def test_partial_window_write_fails_instead_of_reporting_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-counting after the write is what makes a window atomic in the report."""

    repository = _WindowRepository([(0, 0), (1, 1)])
    _stub_window_reads(monkeypatch, uplinks=[_uplink(True), _uplink(True)])

    with pytest.raises(ValueError, match="post-write count mismatch"):
        backfill_windows.backfill_window(
            _window_source(),
            start=_WINDOW_START,
            stop=_WINDOW_STOP,
            repository=cast(Any, repository),
        )


def test_backfill_reports_have_one_shared_direct_owner() -> None:
    """Keep producer and merger report construction out of their I/O CLIs."""
    window = backfill_reports.build_window_report(
        start="2026-01-01T00:00:00Z",
        stop="2026-01-02T00:00:00Z",
        uplink_count=4,
        payload_count=3,
        reused_existing_rows=False,
        refreshed_existing_rows=True,
    )
    report = backfill_reports.build_backfill_report(
        apply=False,
        refresh_existing=True,
        window_start="2026-01-01T00:00:00Z",
        window_end="2026-01-02T00:00:00Z",
        device_name="sensor-1",
        uplink_count=4,
        payload_count=3,
        persisted_uplink_count=None,
        distinct_device_count=None,
        persisted_earliest=None,
        persisted_latest=None,
        windows=[window],
    )

    assert window["uplinks_without_decoded_payload"] == 1
    assert window["refreshed_existing_rows"] is True
    assert report["schema_version"] == 1
    assert report["device_name"] == "sensor-1"
    assert report["persisted_uplink_count"] is None
    assert report["credentials_in_report"] is False
    assert json.loads(json.dumps(report)) == report
    assert not hasattr(sensor_backfill, "build_backfill_report")
    assert not hasattr(merge_backfill_reports, "merge_report_parts")
    assert not hasattr(merge_backfill_reports, "_read_report")


def test_influx_retry_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retry a transient Influx failure a bounded number of times."""

    attempts = 0
    delays: list[int] = []

    def operation() -> int:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise OSError("transient")
        return 42

    monkeypatch.setattr(backfill_windows.time, "sleep", delays.append)

    assert backfill_windows.with_influx_retry(operation, "test") == 42
    assert attempts == 3
    assert delays == [1, 2]


def test_backfill_report_merge_requires_contiguous_verified_parts() -> None:
    """Merge backfill parts only when their verified windows are contiguous."""

    def part(start: str, stop: str, count: int) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "apply": True,
            "window_start": start,
            "window_end": stop,
            "uplink_count": count,
            "uplinks_with_payload_count": count - 1,
            "persisted_uplink_count": count,
            "credentials_in_report": False,
            "windows": [{"start": start, "stop": stop, "uplinks": count}],
        }

    first = part("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", 42)
    second = part("2026-02-01T00:00:00Z", "2026-03-01T00:00:00Z", 58)

    report = merge_report_parts([second, first])

    assert report["uplink_count"] == 100
    assert report["uplinks_with_payload_count"] == 98
    assert report["uplinks_without_decoded_payload_count"] == 2
    assert report["merged_part_count"] == 2
    assert report["credentials_in_report"] is False
    assert json.loads(json.dumps(report)) == report

    second["window_start"] = "2026-02-02T00:00:00Z"
    with pytest.raises(ValueError, match="not contiguous"):
        merge_report_parts([first, second])
