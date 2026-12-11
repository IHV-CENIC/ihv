"""Keep safe source and per-sink outcomes available after a collector failure."""

from __future__ import annotations
import json
from urllib.error import HTTPError
import pytest
from sensors.purpleair import sync


def sample():
    return {
        "sensor_index": 286076,
        "last_seen": 1785781103,
        "name": "fixture",
        "uptime": 120,
        "humidity": 30,
    }


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(sync, "_fetch_api_sample", lambda *_a, **_kw: sample())
    monkeypatch.setattr(sync, "_write_thingsboard", lambda **_kw: 1)
    monkeypatch.setattr(sync, "_write_influxdb", lambda **_kw: 1)
    values = {
        "PURPLEAIR_API_KEY": "api-key-secret",
        "THINGSBOARD_URL": "https://tb.example.test",
        "THINGSBOARD_DEVICE_TOKEN": "tb-token-secret",
        "INFLUXDB_URL": "https://influx.example.test",
        "INFLUXDB_ORG": "IHV",
        "INFLUXDB_BUCKET": "ihv",
        "INFLUXDB_TOKEN": "influx-token-secret",
        "POD_UID": "fixture-pod-uid",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(sync.sys, "argv", ["purpleair-sync"])


def test_partial_failure_retains_both_outcomes_without_error_credentials(
    cli, monkeypatch, capsys
):
    """Report each sink's outcome after one sink fails and keep credentials out of output."""
    calls = []

    def fail(**_kw):
        raise OSError(
            "https://tb.example.test/api/v1/tb-token-secret api-key-secret influx-token-secret"
        )

    monkeypatch.setattr(sync, "_write_thingsboard", fail)
    monkeypatch.setattr(sync, "_write_influxdb", lambda **kw: calls.append(kw["records"]) or 1)
    assert sync.main() == 1
    captured = capsys.readouterr()
    assert all(
        value not in captured.out + captured.err
        for value in ["tb-token-secret", "api-key-secret", "influx-token-secret"]
    )
    report = json.loads(captured.out)
    assert (
        len(calls) == 1
        and report["influxdbWritten"] == 1
        and report["thingsboardWritten"] == 0
    )
    assert report["sinks"]["thingsboard"]["status"] == "failed"
    assert report["sinks"]["thingsboard"]["errorType"] == "OSError"
    assert (
        report["sinks"]["influxdb"]["status"] == "accepted"
        and report["sinks"]["influxdb"]["acceptedRecords"] == 1
    )
    assert report["deliveryVerified"] is False
    assert (
        report["source"]["timestamp"] == 1785781103000
        and len(report["source"]["sha256"]) == 64
    )
    assert report["execution"]["podUid"] == "fixture-pod-uid" and report["execution"]["id"]
    assert all(value["durationSeconds"] >= 0 for value in report["sinks"].values())


def test_source_failure_retains_safe_status_and_skips_sinks(cli, monkeypatch, capsys):
    """Report a safe source failure status and attempt no sink write without a record."""

    def fail(*_a, **_kw):
        raise HTTPError(
            "https://api.example.test/api-key-secret", 502, "tb-token-secret", {}, None
        )

    monkeypatch.setattr(sync, "_fetch_api_sample", fail)
    monkeypatch.setattr(
        sync, "_write_thingsboard", lambda **_kw: pytest.fail("No source record exists")
    )
    monkeypatch.setattr(
        sync, "_write_influxdb", lambda **_kw: pytest.fail("No source record exists")
    )
    assert sync.main() == 1
    captured = capsys.readouterr()
    assert (
        "api-key-secret" not in captured.out + captured.err
        and "tb-token-secret" not in captured.out + captured.err
    )
    report = json.loads(captured.out)
    assert (
        report["source"]["status"] == "failed"
        and report["source"]["errorType"] == "HTTPError"
        and report["source"]["httpStatus"] == 502
    )
    assert all(value["status"] == "not_attempted" for value in report["sinks"].values())
    assert report["execution"]["id"]


def test_success_distinguishes_accepted_submissions_from_verified_delivery(cli, capsys):
    """Report accepted sink writes on success but never claim verified delivery."""
    assert sync.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["thingsboardWritten"] == report["influxdbWritten"] == 1
    assert list(report)[:8] == [
        "sensorIndex",
        "sensorName",
        "timestamp",
        "fieldCount",
        "fields",
        "thingsboardWritten",
        "influxdbWritten",
        "dryRun",
    ]
    assert report["deliveryVerified"] is False
    assert all(
        value["status"] == "accepted" and value["acceptedRecords"] == 1
        for value in report["sinks"].values()
    )
    assert (
        report["source"]["status"] == "fetched"
        and report["source"]["durationSeconds"] >= 0
        and report["execution"]["durationSeconds"] >= 0
    )


def test_source_hash_is_stable_and_execution_identity_changes(cli, monkeypatch, capsys):
    """Hash the same source record the same in any key order, with a new run ID each run."""
    assert sync.main() == 0
    first = json.loads(capsys.readouterr().out)
    monkeypatch.setattr(
        sync, "_fetch_api_sample", lambda *_a, **_kw: dict(reversed(list(sample().items())))
    )
    assert sync.main() == 0
    second = json.loads(capsys.readouterr().out)
    assert (
        first["source"]["sha256"] == second["source"]["sha256"]
        and first["execution"]["id"] != second["execution"]["id"]
    )


def test_fingerprint_preserves_nonfinite_measurement_exclusion(cli, monkeypatch, capsys):
    """Drop a non-finite measurement from the fields and hash the normalized record."""
    payload = sample()
    payload["humidity"] = float("nan")
    monkeypatch.setattr(sync, "_fetch_api_sample", lambda *_a, **_kw: payload)
    assert sync.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert "humidityPct" not in report["fields"]
    assert report["source"]["hashScope"] == "normalized-api-telemetry-record"
    assert len(report["source"]["sha256"]) == 64


@pytest.mark.parametrize("phase", ["source", "thingsboard", "influxdb"])
def test_consumed_http_error_closes_its_response(cli, monkeypatch, capsys, phase):
    """Close the response of an HTTP error in any phase and report only its status."""
    import io

    response = io.BytesIO(b"fixture private response")
    error = HTTPError(
        "https://fixture.invalid/fixture-token", 503, "fixture-token", {}, response
    )

    def fail(*_args, **_kwargs):
        raise error

    target = {
        "source": "_fetch_api_sample",
        "thingsboard": "_write_thingsboard",
        "influxdb": "_write_influxdb",
    }[phase]
    monkeypatch.setattr(sync, target, fail)
    try:
        assert sync.main() == 1
        assert response.closed
        captured = capsys.readouterr()
        assert "fixture-token" not in captured.out + captured.err
        report = json.loads(captured.out)
        outcome = report["source"] if phase == "source" else report["sinks"][phase]
        assert outcome["errorType"] == "HTTPError" and outcome["httpStatus"] == 503
    finally:
        error.close()


def test_response_cleanup_failure_keeps_other_sink_outcome(cli, monkeypatch, capsys):
    """Report a response close failure and still keep the other sink's outcome."""
    import io

    error = HTTPError("https://fixture.invalid", 503, "fixture-token", {}, io.BytesIO())
    close = error.close

    def close_failure():
        close()
        raise OSError("fixture-token")

    def fail(**_kwargs):
        raise error

    monkeypatch.setattr(error, "close", close_failure)
    monkeypatch.setattr(sync, "_write_thingsboard", fail)
    try:
        assert sync.main() == 1
        captured = capsys.readouterr()
        report = json.loads(captured.out)
        assert report["sinks"]["thingsboard"]["responseCloseErrorType"] == "OSError"
        assert report["sinks"]["influxdb"]["acceptedRecords"] == 1
        assert "fixture-token" not in captured.out + captured.err
    finally:
        close()
