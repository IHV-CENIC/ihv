"""Regression coverage for bounded PurpleAir history download and replay."""

from __future__ import annotations

from io import BytesIO
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

import pytest

from sensors.purpleair import api_telemetry, request_contract
from sensors.purpleair.historical import backfill as backfill_historical
from sensors.purpleair.historical import cache as historical_cache
from sensors.purpleair.historical import live_tail as historical_live_tail
from sensors.purpleair.historical import replay as historical_replay
from sensors.purpleair.historical import request_plan as historical_request_plan
from sensors.purpleair.historical import source as historical_source
from sensors.purpleair.historical import verify as verify_historical


def _history_row(timestamp: int, *, value_a: float, value_b: float) -> dict[str, object]:
    """Return one complete representative cached historical row."""

    row: dict[str, object] = {
        "time_stamp": timestamp,
        "rssi": -65.5,
        "uptime": 10.25,
        "humidity": 31.5,
        "temperature": 92.25,
        "pressure": 1002.4,
    }
    for field in request_contract.HISTORICAL_FIELDS:
        row.setdefault(field, value_b if field.endswith("_b") else value_a)
    return row


def _cache() -> dict[str, object]:
    """Return a two-resolution history cache for sink tests."""

    return {
        "schemaVersion": historical_cache.CACHE_SCHEMA_VERSION,
        "sensorIndex": 286076,
        "fields": list(request_contract.HISTORICAL_FIELDS),
        "requests": [
            {
                "average_minutes": 1440,
                "start_timestamp": 100,
                "end_timestamp": 200,
                "rows": [_history_row(110, value_a=1.0, value_b=9.0)],
            },
            {
                "average_minutes": 10,
                "start_timestamp": 200,
                "end_timestamp": 300,
                "rows": [_history_row(210, value_a=2.0, value_b=8.0)],
            },
        ],
    }


def test_history_plan_source_and_cache_expose_direct_owner_surfaces() -> None:
    """Keep inert request policy and filesystem cache ownership outside API download."""

    assert historical_request_plan.__all__ == [
        "FIRST_LIVE_TIMESTAMP",
        "HistoryWindow",
        "SENSOR_CREATED_TIMESTAMP",
        "history_url",
        "plan_history_windows",
    ]
    assert historical_cache.__all__ == [
        "CACHE_SCHEMA_VERSION",
        "cache_summary",
        "load_history_cache",
    ]
    assert historical_source.__all__ == [
        "API_REQUEST_INTERVAL_SECONDS",
        "download_history",
    ]
    moved_names = set(historical_request_plan.__all__) | set(historical_cache.__all__)
    assert moved_names.isdisjoint(vars(historical_source))
    assert "_get_api_json" not in vars(historical_request_plan)
    assert "_get_api_json" not in vars(historical_cache)


def test_history_download_persists_a_private_reusable_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Persist the downloaded cache through the command and validate its reuse."""

    path = tmp_path / "nested" / "history.json"
    payload = _cache()

    monkeypatch.setattr(
        sys, "argv", ["backfill_historical", "--download", "--cache", str(path)]
    )
    monkeypatch.setattr(backfill_historical, "require_incluster_runtime", lambda *_args: None)
    monkeypatch.setattr(
        backfill_historical, "load_environment_value", lambda *_args: "test-key"
    )
    monkeypatch.setattr(backfill_historical, "download_history", lambda **_kwargs: payload)

    assert backfill_historical.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {**historical_cache.cache_summary(payload), "cache": str(path)}

    assert path.stat().st_mode & 0o777 == 0o600
    assert historical_cache.load_history_cache(path, sensor_index=286076) == payload
    assert historical_cache.cache_summary(payload) == {
        "sensorIndex": 286076,
        "requestCount": 2,
        "rowCount": 2,
        "rowsByAverageMinutes": {"1440": 1, "10": 1},
        "firstTimestamp": 110,
        "lastTimestamp": 210,
    }

    source = Path(historical_cache.__file__).read_text(encoding="utf-8")
    assert "write_history_cache" not in source
    assert "write_json_object_atomically" not in source
    assert ".with_suffix(" not in source


def test_history_plan_is_gapless_nonoverlapping_and_coarse_to_fine() -> None:
    """Cover the full pre-live range with bounded daily, hourly, and ten-minute calls."""

    windows = historical_request_plan.plan_history_windows()

    assert [window.average_minutes for window in windows] == [1440, 60, 60, 10, 10]
    assert windows[0].start_timestamp == historical_request_plan.SENSOR_CREATED_TIMESTAMP
    assert windows[-1].end_timestamp == historical_request_plan.FIRST_LIVE_TIMESTAMP
    assert all(
        current.end_timestamp == following.start_timestamp
        for current, following in zip(windows, windows[1:], strict=False)
    )


def test_download_spaces_requests_and_preserves_every_returned_channel() -> None:
    """Spend API points once per planned request without applying an A/B quality filter."""

    windows = historical_request_plan.plan_history_windows()
    sleeps: list[float] = []

    def fetch(url: str, key: str) -> object:
        assert key == "api-key"
        query = parse_qs(urlparse(url).query)
        timestamp = int(query["start_timestamp"][0])
        values = _history_row(timestamp, value_a=1.25, value_b=9.75)
        response_fields = [
            "time_stamp",
            *reversed(request_contract.HISTORICAL_FIELDS),
        ]
        return {
            "fields": response_fields,
            "data": [[values[field] for field in response_fields]],
        }

    payload = historical_source.download_history(
        api_key="api-key",
        sensor_index=286076,
        windows=windows,
        fetch_json=fetch,
        sleep=sleeps.append,
    )

    assert sleeps == [historical_source.API_REQUEST_INTERVAL_SECONDS] * 4
    assert historical_cache.cache_summary(payload)["rowCount"] == 5
    records = historical_replay.telemetry_records(payload)
    assert records[0]["values"]["pm2_5Cf1A"] == 1.25
    assert records[0]["values"]["pm2_5Cf1B"] == 9.75


def test_download_discards_only_utc_aligned_edge_duplicates() -> None:
    """Assign an aggregation bucket returned before a request start to the prior tier."""

    window = historical_request_plan.HistoryWindow(
        average_minutes=60,
        start_timestamp=3700,
        end_timestamp=7300,
    )
    fields = ["time_stamp", *request_contract.HISTORICAL_FIELDS]
    edge = _history_row(3600, value_a=1.0, value_b=2.0)
    inside = _history_row(7200, value_a=3.0, value_b=4.0)

    payload = historical_source.download_history(
        api_key="api-key",
        sensor_index=286076,
        windows=[window],
        fetch_json=lambda *_: {
            "fields": fields,
            "data": [[row[field] for field in fields] for row in (edge, inside)],
        },
    )

    assert [row["time_stamp"] for row in payload["requests"][0]["rows"]] == [7200]


def test_historical_adapter_uses_stable_numeric_types_and_resolution() -> None:
    """Retain averaged precision without changing integer metadata field types."""

    record = api_telemetry.historical_telemetry_record(
        _history_row(123, value_a=1.1, value_b=9.9),
        sensor_index=286076,
        average_minutes=60,
    )

    assert record["ts"] == 123000
    assert record["values"]["sensorIndex"] == "286076"
    assert record["values"]["sampleAverageMinutes"] == 60
    assert record["values"]["humidityPct"] == 31.5
    assert record["values"]["wifiRssiDbm"] == -65.5
    assert record["values"]["uptimeSeconds"] == 10


def test_apply_backfill_batches_both_sinks_and_retries_idempotently() -> None:
    """Replay all cached records to both sinks and account for transient retries."""

    thingsboard_batches: list[list[dict[str, object]]] = []
    influxdb_batches: list[list[dict[str, object]]] = []
    sleep_calls: list[float] = []
    thingsboard_attempts = 0

    def write_thingsboard(**kwargs: object) -> int:
        nonlocal thingsboard_attempts
        thingsboard_attempts += 1
        if thingsboard_attempts == 1:
            raise URLError("retry")
        records = kwargs["records"]
        assert isinstance(records, list)
        thingsboard_batches.append(records)
        return len(records)

    def write_influxdb(**kwargs: object) -> int:
        assert kwargs["org"] == "Iron Horse Vineyards"
        assert kwargs["influxdb_url"] == "http://127.0.0.1:18086"
        records = kwargs["records"]
        assert isinstance(records, list)
        influxdb_batches.append(records)
        return len(records)

    report = historical_replay.apply_backfill(
        cache=_cache(),
        runtime={
            "THINGSBOARD_URL": "https://thingsboard.example.test",
            "THINGSBOARD_DEVICE_TOKEN": "tb-token",
            "INFLUXDB_URL": "http://cluster-influx",
            "INFLUXDB_ORG": "Iron Horse Vineyards",
            "INFLUXDB_BUCKET": "ihv",
            "INFLUXDB_TOKEN": "influx-token",
        },
        influxdb_url="http://127.0.0.1:18086",
        write_thingsboard=write_thingsboard,
        write_influxdb=write_influxdb,
        sleep=sleep_calls.append,
    )

    assert [len(batch) for batch in thingsboard_batches] == [2]
    assert [len(batch) for batch in influxdb_batches] == [2]
    assert sleep_calls == [historical_replay.WRITE_RETRY_DELAY_SECONDS]
    assert report["thingsboardWritten"] == 2
    assert report["thingsboardRetries"] == 1
    assert report["influxdbWritten"] == 2
    assert report["channelPolicy"] == "preserve-all-a-b-values"


def test_live_tail_readback_rebuilds_stable_influxdb_types() -> None:
    """Restore exact live timestamps without reintroducing mixed numeric field types."""

    records = historical_live_tail.live_records_from_timeseries(
        {
            "sensorIndex": [{"ts": 123000, "value": "286076"}],
            "sensorName": [{"ts": 123000, "value": "Iron Horse Vineyards"}],
            "confidencePct": [{"ts": 123000, "value": "49"}],
            "humidityPct": [{"ts": 123000, "value": "30.0"}],
            "pm2_5Cf1A": [{"ts": 123000, "value": "1.33"}],
            "pm2_5Cf1B": [{"ts": 123000, "value": "9.02"}],
        }
    )

    assert records == [
        {
            "ts": 123000,
            "values": {
                "sensorIndex": "286076",
                "sensorName": "Iron Horse Vineyards",
                "confidencePct": 49,
                "humidityPct": 30.0,
                "pm2_5Cf1A": 1.33,
                "pm2_5Cf1B": 9.02,
            },
        }
    ]


def test_historical_command_delegates_runtime_ownership() -> None:
    """Keep replay and live-tail implementations out of the CLI coordinator."""

    source = Path(backfill_historical.__file__).read_text(encoding="utf-8")

    assert backfill_historical.__all__ == [
        "DEFAULT_API_ENV_PATH",
        "DEFAULT_CACHE_PATH",
        "DEFAULT_REPORT_PATH",
        "DEFAULT_RUNTIME_ENV_PATH",
        "DEFAULT_THINGSBOARD_CONFIG",
        "main",
    ]
    assert "def telemetry_records(" not in source
    assert "def _retry_write(" not in source
    assert "def apply_backfill(" not in source
    assert "def live_records_from_timeseries(" not in source
    assert "def restore_live_tail_to_influxdb(" not in source
    assert "historical_replay.apply_backfill(" in source
    assert "historical_live_tail.restore_live_tail_to_influxdb(" in source


def test_historical_commands_use_atomic_report_persistence_directly() -> None:
    """Keep completed evidence atomic without a CLI-owned forwarding facade."""

    for module in (backfill_historical, verify_historical):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "write_json_object_atomically" in source
        assert "write_report" not in source
        assert ".with_suffix(" not in source


def test_thingsboard_verification_includes_the_exclusive_end_boundary(monkeypatch) -> None:
    """Read the final cached point despite ThingsBoard's exclusive endTs contract."""

    captured: dict[str, object] = {}
    expected_records = [
        {
            "ts": 123000,
            "values": {"sensorIndex": "286076", "humidityPct": 31.5},
        }
    ]
    monkeypatch.setattr(
        verify_historical,
        "load_authenticated_session",
        lambda _path: object(),
    )
    monkeypatch.setattr(
        verify_historical._reference_device,
        "find_device",
        lambda _session, **_kwargs: object(),
    )
    monkeypatch.setattr(
        verify_historical._reference_device,
        "device_id",
        lambda _device: "device-id",
    )

    def fetch_rows(*_args: object, **kwargs: object) -> object:
        captured.update(kwargs)
        return {
            "sensorIndex": [{"ts": 123000, "value": "286076"}],
            "humidityPct": [{"ts": 123000, "value": "31.5"}],
        }

    monkeypatch.setattr(verify_historical, "fetch_timeseries_rows", fetch_rows)

    assert (
        verify_historical.verify_thingsboard(
            expected_records=expected_records,
            config_path=backfill_historical.DEFAULT_THINGSBOARD_CONFIG,
        )
        == 1
    )
    assert captured["end_ts"] == 123001


def test_influx_verification_compares_mixed_field_types_without_pivot(monkeypatch) -> None:
    """Keep integer and float series narrow while proving exact canonical values."""

    captured: dict[str, object] = {}
    expected_records = [
        {
            "ts": 123000,
            "values": {
                "sensorIndex": "286076",
                "humidityPct": 31.5,
                "uptimeSeconds": 615,
            },
        }
    ]
    rows = [
        {
            "_time": "1970-01-01T00:02:03Z",
            "_field": "humidityPct",
            "_value": "31.5",
            "sensor_index": "286076",
        },
        {
            "_time": "1970-01-01T00:02:03Z",
            "_field": "uptimeSeconds",
            "_value": "615",
            "sensor_index": "286076",
        },
    ]

    def query(
        base_url: str,
        token: str,
        org: str,
        query: str,
        *,
        timeout: int,
    ) -> list[dict[str, str]]:
        captured.update(
            base_url=base_url,
            token=token,
            org=org,
            query=query,
            timeout=timeout,
        )
        return rows

    monkeypatch.setattr(verify_historical, "_stream_flux_csv_rows", query)

    assert (
        verify_historical.verify_influxdb(
            expected_records=expected_records,
            sensor_index=286076,
            influxdb_url="http://influx.example.test",
            org="Iron Horse Vineyards",
            bucket="ihv",
            token="admin-token",
        )
        == 1
    )
    flux = captured["query"]
    assert isinstance(flux, str)
    assert "pivot(" not in flux
    assert 'r.sensor_index == "286076"' in flux
    assert captured["base_url"] == "http://influx.example.test"
    assert captured["org"] == "Iron Horse Vineyards"
    assert captured["token"] == "admin-token"
    assert captured["timeout"] == 120


def test_influx_verification_retains_domain_http_error(monkeypatch) -> None:
    """Translate shared transport failures into the verifier's operator-facing error."""

    def query(*_args: object, **_kwargs: object) -> object:
        raise HTTPError(
            "http://influx.example.test/api/v2/query",
            400,
            "Bad Request",
            {},
            BytesIO(b"invalid Flux source"),
        )

    monkeypatch.setattr(verify_historical, "_stream_flux_csv_rows", query)

    with pytest.raises(
        ValueError,
        match="InfluxDB PurpleAir verification query failed: invalid Flux source",
    ):
        verify_historical.verify_influxdb(
            expected_records=[
                {
                    "ts": 123000,
                    "values": {"sensorIndex": "286076", "humidityPct": 31.5},
                }
            ],
            sensor_index=286076,
            influxdb_url="http://influx.example.test",
            org="Iron Horse Vineyards",
            bucket="ihv",
            token="admin-token",
        )


def test_source_history_uptime_preserves_elapsed_seconds_and_pm_values() -> None:
    """Use retained API samples to distinguish seconds from a sixtyfold conversion."""
    fixture = json.loads(
        (Path(__file__).parents[3] / "fixtures" / "purpleair_uptime_units.json").read_text()
    )
    records = [
        api_telemetry.historical_telemetry_record(row, sensor_index=286076, average_minutes=10)
        for row in fixture["history_rows"]
    ]
    assert [r["values"]["uptimeSeconds"] for r in records] == [394169, 394769, 395369]
    assert [r["ts"] for r in records] == [1794207600000, 1794208200000, 1794208800000]
    assert [r["values"]["pm2_5AtmA"] for r in records] == [0.5, 1.4, 1.4]
    assert [r["values"]["pm2_5AtmB"] for r in records] == [3.5, 5.1, 6.4]
    assert all(r["values"]["sampleAverageMinutes"] == 10 for r in records)
    assert all(type(r["values"]["uptimeSeconds"]) is int for r in records)


def test_live_uptime_minutes_still_match_independent_local_seconds() -> None:
    """Keep the observed live endpoint contract separate from history and local JSON."""
    fixture = json.loads(
        (Path(__file__).parents[3] / "fixtures" / "purpleair_uptime_units.json").read_text()
    )
    control = fixture["live_control"]
    live = api_telemetry.api_telemetry_record(
        dict(sensor_index=286076, last_seen=1794472854, uptime=control["uptime"])
    )
    assert live["values"]["uptimeSeconds"] == 659160
    assert (
        control["local_uptime_seconds"]
        - live["values"]["uptimeSeconds"]
        - control["source_elapsed_seconds"]
    ) == 13


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, 0),
        (10.25, 10),
        (10.75, 11),
        (None, None),
        (True, None),
        ("10", None),
        (float("nan"), None),
        (float("inf"), None),
    ],
)
def test_history_uptime_keeps_integer_sink_type_and_invalid_value_policy(value, expected):
    """Round usable historical seconds and omit unavailable counters without losing data."""
    record = api_telemetry.historical_telemetry_record(
        {"time_stamp": 123, "uptime": value, "humidity": 31.5},
        sensor_index=286076,
        average_minutes=10,
    )
    assert record["values"]["humidityPct"] == 31.5
    if expected is None:
        assert "uptimeSeconds" not in record["values"]
    else:
        assert record["values"]["uptimeSeconds"] == expected
        assert type(record["values"]["uptimeSeconds"]) is int
