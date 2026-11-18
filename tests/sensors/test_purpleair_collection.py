"""Regression coverage for PurpleAir source, normalization, and dual-sink collection."""

from __future__ import annotations

from datetime import timezone
import json

import pytest

from sensors.transport.http_transport import HttpResponse
from sensors.purpleair import (
    api_telemetry,
    influxdb_sink,
    source,
    sync,
    telemetry,
    telemetry_values,
)


def _payload() -> dict[str, object]:
    """Return one representative two-channel PurpleAir local JSON sample."""

    return {
        "SensorId": "aa:bb:cc:dd:ee:ff",
        "DateTime": "2026/08/03T12:34:56z",
        "version": "7.04",
        "hardwareversion": "3.0",
        "place": "outside",
        "lat": 38.45,
        "lon": -122.89,
        "current_temp_f": 77.25,
        "current_humidity": 42,
        "current_dewpoint_f": 52.1,
        "pressure": 1008.7,
        "rssi": -61,
        "uptime": 1234,
        "period": 120,
        "httpsuccess": 10,
        "httpsends": 12,
        "pm2.5_aqi": 31,
        "pm2.5_aqi_b": 35,
        "pm1_0_cf_1": 1.1,
        "pm1_0_cf_1_b": 1.3,
        "pm2_5_cf_1": 4.2,
        "pm2_5_cf_1_b": 4.8,
        "pm10_0_cf_1": 7.2,
        "pm10_0_cf_1_b": 7.8,
        "pm1_0_atm": 1.0,
        "pm1_0_atm_b": 1.2,
        "pm2_5_atm": 4.0,
        "pm2_5_atm_b": 4.6,
        "pm10_0_atm": 7.0,
        "pm10_0_atm_b": 7.6,
        "p_0_3_um": 111,
        "p_0_3_um_b": 121,
    }


def _api_sample() -> dict[str, object]:
    """Return one representative PurpleAir real-time API sensor object."""

    return {
        "sensor_index": 286076,
        "last_seen": 1785781103,
        "name": "Iron Horse Vineyards",
        "location_type": 0,
        "firmware_version": "7.04",
        "hardware": "3.0+BME68X+PMSX003-A+PMSX003-B",
        "confidence": 50,
        "channel_flags": 0,
        "channel_state": 3,
        "rssi": -54,
        "uptime": 120,
        "temperature": 92,
        "humidity": 30,
        "pressure": 1002.33,
        "pm2.5_cf_1_a": 2.18,
        "pm2.5_cf_1_b": 9.25,
    }


def test_source_accepts_deployed_and_iso_utc_timestamps() -> None:
    """Preserve source time across both documented and deployed firmware syntax."""

    slash = telemetry_values.parse_sensor_timestamp("2026/08/03T12:34:56z")
    iso = telemetry_values.parse_sensor_timestamp("2026-08-03T12:34:56Z")
    offset = telemetry_values.parse_sensor_timestamp("2026-08-03T05:34:56-07:00")

    assert slash == iso == offset
    assert slash.tzinfo == timezone.utc


def test_source_retains_its_timezone_diagnostic() -> None:
    """Keep PurpleAir field context around the repository strict-time parser."""

    with pytest.raises(
        ValueError,
        match="^PurpleAir DateTime must include a timezone$",
    ):
        telemetry_values.parse_sensor_timestamp("2026-08-03T12:34:56")


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "not an object"),
        ({"DateTime": "2026-08-03T12:34:56Z"}, "SensorId"),
        ({"SensorId": "sensor"}, "DateTime"),
        ({"SensorId": "sensor", "DateTime": "2026-08-03T12:34:56"}, "timezone"),
    ],
)
def test_source_rejects_unsafe_identity_or_time(payload: object, message: str) -> None:
    """Do not invent identities or timestamps for malformed local responses."""

    with pytest.raises(ValueError, match=message):
        source.fetch_local_sample(fetch_json=lambda _: payload)


def test_telemetry_preserves_channels_and_filters_nonfinite_values() -> None:
    """Keep A/B quality evidence while excluding invalid numeric fields."""

    payload = _payload()
    payload["p_0_5_um"] = float("nan")
    payload["p_0_5_um_b"] = True

    record = telemetry.telemetry_record(payload)

    assert record["ts"] == 1785760496000
    assert record["values"]["sensorId"] == "aa:bb:cc:dd:ee:ff"
    assert record["values"]["pm2_5Cf1A"] == 4.2
    assert record["values"]["pm2_5Cf1B"] == 4.8
    assert record["values"]["pm2_5AqiA"] == 31
    assert record["values"]["pm2_5AqiB"] == 35
    assert "particles0_5umA" not in record["values"]
    assert "particles0_5umB" not in record["values"]


def test_api_source_and_telemetry_preserve_exact_sensor_and_channels() -> None:
    """Use cloud source time while retaining the observed A/B discrepancy."""

    calls: list[tuple[str, str]] = []
    sample = source.fetch_api_sample(
        "api-key",
        fetch_json=lambda url, key: calls.append((url, key)) or {"sensor": _api_sample()},
    )
    record = api_telemetry.api_telemetry_record(sample)

    assert calls == [(source.api_sensor_url(), "api-key")]
    assert record["ts"] == 1785781103000
    assert record["values"]["sensorIndex"] == "286076"
    assert record["values"]["sensorPlacement"] == "outside"
    assert record["values"]["uptimeSeconds"] == 7200
    assert record["values"]["confidencePct"] == 50
    assert record["values"]["channelFlags"] == 0
    assert record["values"]["channelState"] == 3
    assert record["values"]["pm2_5Cf1A"] == 2.18
    assert record["values"]["pm2_5Cf1B"] == 9.25
    assert record["values"]["humidityPct"] == 30.0
    assert record["values"]["wifiRssiDbm"] == -54.0


def test_purpleair_timestamp_boundaries_share_strict_integer_validation() -> None:
    """Reuse one primitive rule while retaining boundary-specific diagnostics."""

    sample = _api_sample()
    sample["last_seen"] = -1
    with pytest.raises(
        ValueError,
        match="PurpleAir API sensor requires a non-negative integer last_seen",
    ):
        source.fetch_api_sample(
            "api-key",
            fetch_json=lambda _url, _key: {"sensor": sample},
        )
    with pytest.raises(
        ValueError,
        match="PurpleAir API sample requires a non-negative integer last_seen",
    ):
        api_telemetry.api_telemetry_record(sample)
    with pytest.raises(
        ValueError,
        match="PurpleAir history row requires a non-negative integer time_stamp",
    ):
        api_telemetry.historical_telemetry_record(
            {"time_stamp": True},
            sensor_index=286076,
            average_minutes=60,
        )
    with pytest.raises(
        ValueError,
        match="PurpleAir telemetry record requires a non-negative integer ts",
    ):
        influxdb_sink.line_protocol({"ts": 1.5, "values": {}})


def test_shared_purpleair_integer_owner_rejects_coercion() -> None:
    """Keep booleans, floats, strings, and negative integers outside the timestamp contract."""

    assert telemetry_values.required_nonnegative_integer(0, error_message="invalid") == 0
    for value in (True, 1.0, "1", -1, None):
        with pytest.raises(ValueError, match="invalid"):
            telemetry_values.required_nonnegative_integer(value, error_message="invalid")


def test_influx_line_protocol_uses_stable_measurement_tags_and_fields() -> None:
    """Write one queryable measurement without pretending the Wi-Fi sensor has a DevEUI."""

    line = influxdb_sink.line_protocol(
        {
            "ts": 1234,
            "values": {
                "sensorId": "aa:bb cc",
                "pm2_5Cf1A": 4.2,
                "uptimeSeconds": 12,
                "sensorPlacement": 'out"side',
            },
        }
    )

    assert line.startswith("purpleair,device_name=PurpleAir-IHV,sensor_index=aa:bb\\ cc ")
    assert 'sensorPlacement="out\\"side"' in line
    assert "pm2_5Cf1A=4.2" in line
    assert "uptimeSeconds=12i" in line
    assert line.endswith(" 1234")


def test_influx_sink_uses_bucket_scoped_v2_write_contract() -> None:
    """Send line protocol with millisecond precision and token auth."""

    calls: list[tuple[str, str, bytes, int, str | None]] = []
    record = telemetry.telemetry_record(_payload())

    def post(
        endpoint: str,
        *,
        token: str,
        payload: bytes,
        timeout: int,
        user_agent: str | None = None,
    ) -> HttpResponse:
        calls.append((endpoint, token, payload, timeout, user_agent))
        return HttpResponse(204, b"")

    written = influxdb_sink.write_telemetry(
        influxdb_url="https://influx.example.test/",
        org="IHV org",
        bucket="ihv",
        token="secret-token",
        records=[record],
        post=post,
    )

    assert written == 1
    assert len(calls) == 1
    assert calls[0][0] == (
        "https://influx.example.test/api/v2/write?org=IHV+org&bucket=ihv&precision=ms"
    )
    assert calls[0][1] == "secret-token"
    assert calls[0][2].startswith(b"purpleair,")
    assert calls[0][3:] == (30, influxdb_sink.USER_AGENT)


def test_sync_attempts_both_sinks_and_reports_a_partial_failure(monkeypatch) -> None:
    """A transient failure in one sink must not suppress the other idempotent write."""

    influx_calls: list[list[dict[str, object]]] = []
    monkeypatch.setattr(sync, "_fetch_api_sample", lambda *_args, **_kwargs: _api_sample())

    def fail_thingsboard(**_: object) -> int:
        raise OSError("offline")

    monkeypatch.setattr(sync, "_write_thingsboard", fail_thingsboard)
    monkeypatch.setattr(
        sync,
        "_write_influxdb",
        lambda **kwargs: influx_calls.append(kwargs["records"]) or 1,
    )

    with pytest.raises(RuntimeError, match="ThingsBoard: OSError"):
        sync.sync_sample(
            api_key="api-key",
            sensor_index=286076,
            thingsboard_url="https://thingsboard.example.test",
            thingsboard_token="tb-token",
            influxdb_url="https://influx.example.test",
            influxdb_org="IHV",
            influxdb_bucket="ihv",
            influxdb_token="influx-token",
        )

    assert len(influx_calls) == 1


def test_sync_dry_run_fetches_without_requiring_sink_credentials(monkeypatch, capsys) -> None:
    """Allow an API source probe without transmitting telemetry to either sink."""

    monkeypatch.setattr(sync, "_fetch_api_sample", lambda *_args, **_kwargs: _api_sample())
    monkeypatch.setenv("PURPLEAIR_API_KEY", "api-key")
    monkeypatch.setattr(sync.sys, "argv", ["purpleair-sync", "--dry-run"])

    assert sync.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["dryRun"] is True
    assert report["sensorIndex"] == 286076
    assert report["thingsboardWritten"] == 0
    assert report["influxdbWritten"] == 0


def test_local_and_api_telemetry_owners_do_not_forward_each_other() -> None:
    """Keep local and API record formats public only from their direct owners."""

    assert telemetry.__all__ == ["canonical_values", "telemetry_record"]
    assert api_telemetry.__all__ == [
        "api_telemetry_record",
        "historical_telemetry_record",
    ]
    assert "parse_sensor_timestamp" not in source.__dict__
    assert telemetry_values.__all__ == [
        "parse_sensor_timestamp",
        "required_nonnegative_integer",
    ]
    assert not hasattr(telemetry_values, "finite_number")
    assert not hasattr(telemetry, "api_telemetry_record")
    assert not hasattr(telemetry, "historical_telemetry_record")
