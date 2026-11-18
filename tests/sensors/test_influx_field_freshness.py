"""Require every active field even while unrelated data remains fresh."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from sensors.influxdb.runtime.active_field_sources import FieldSource, active_fields
from sensors.influxdb.runtime.field_freshness import field_query, freshness_problems
from tests.support.influx_runtime_test_support import watchdog as watchdog


NOW = datetime(2026, 10, 7, 12, tzinfo=timezone.utc)
SOURCES = (
    FieldSource("first", "First", "temperature"),
    FieldSource("second", "Second", "humidity"),
)


def response(rows):
    """Render annotation and repeated-header shapes from Flux's grouped CSV."""
    result = "#datatype,string,long,dateTime:RFC3339,string,string,string\n"
    for device, measurement, stamp in rows:
        result += ",result,table,_time,dev_eui,_measurement,_field\n"
        result += f",,0,{stamp},{device},{measurement},value\n"
    return result


def problems(rows, sources=SOURCES):
    return freshness_problems(response(rows), sources, now=NOW, max_age_minutes=240)


def test_every_active_device_and_approved_field_is_retained():
    """Inactive devices are excluded by policy, never by current query discovery."""
    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/sensor-delivery-audit.json"
        ).read_text()
    )
    expected = {d["dev_eui"] for d in proof["devices"] if d["classification"] == "active"}
    fields = active_fields()
    assert {s.dev_eui for s in fields} == expected
    assert len(fields) == len(set(fields)) == 105
    assert all("battery" not in s.measurement and "BatV" not in s.measurement for s in fields)
    assert {s.measurement for s in fields if s.device_name == "SDI-12-LS-US915-6"} == {
        "device_frmpayload_data_uv_a_irradiance_w_m2"
    }


def test_freshness_keeps_each_source_and_exact_threshold():
    """Each source must pass the age limit, including its exact boundary."""
    stamp = (NOW - timedelta(minutes=240)).isoformat()
    assert not problems([("first", "temperature", stamp), ("second", "humidity", stamp)])
    stale = (NOW - timedelta(minutes=240, seconds=1)).isoformat()
    result = problems([("first", "temperature", stale), ("second", "humidity", stamp)])
    assert len(result) == 1
    assert "First/temperature.value" in result[0]


@pytest.mark.parametrize(
    "stamp", ["", "invalid", "2026-10-07T12:00:00", "2026-10-07T12:01:00Z"]
)
def test_invalid_or_future_timestamp_fails_closed(stamp):
    """Reject invalid and future timestamps instead of reporting fresh data."""
    assert "invalid timestamp" in problems([("first", "temperature", stamp)])[0]


def test_new_diagnostic_or_other_device_cannot_hide_missing_field():
    """Only the required device and measurement can refresh a source field."""
    result = problems(
        [
            ("first", "battery", NOW.isoformat()),
            ("other", "temperature", NOW.isoformat()),
            ("second", "humidity", NOW.isoformat()),
        ]
    )
    assert len(result) == 1
    assert "First/temperature.value: no data" in result[0]


def test_empty_or_malformed_response_fails_for_every_required_field():
    """Every required source must remain missing when Flux returns no valid rows."""
    for raw in ["", "not a Flux response", ",result,table,_time\n,,0,2026-10-07T12:00:00Z\n"]:
        assert len(freshness_problems(raw, SOURCES, now=NOW, max_age_minutes=240)) == 2


def test_query_groups_time_by_identity_and_field_without_value_type_conflicts():
    """Aggregate each source timestamp without combining incompatible value types."""
    query = field_query("ihv", SOURCES)
    assert 'contains(value: r.dev_eui, set: ["first", "second"])' in query
    assert 'r._field == "value"' in query
    assert 'group(columns: ["dev_eui", "_measurement", "_field"])' in query
    assert 'max(column: "_time")' in query
    assert "_value" not in query


def test_watchdog_rejects_missing_active_field_with_fresh_other_points(watchdog, monkeypatch):
    """The scheduled ingest check must consume the policy and propagate its failure."""
    monkeypatch.setenv("INGEST_BUCKETS", "ihv")
    monkeypatch.setattr(watchdog, "active_fields", lambda: SOURCES)
    monkeypatch.setattr(
        watchdog,
        "api",
        Mock(
            side_effect=[
                {"orgs": [{"id": "org", "name": watchdog.ORG}]},
                {"buckets": [{"name": "ihv"}]},
            ]
        ),
    )
    monkeypatch.setattr(
        watchdog,
        "flux",
        Mock(
            return_value=response(
                [("second", "humidity", datetime.now(timezone.utc).isoformat())]
            )
        ),
    )
    watchdog.check_ingest()
    assert len(watchdog.problems) == 1
    assert "First/temperature.value: no data" in watchdog.problems[0]
    assert not watchdog.notes


@pytest.mark.parametrize("age", [0, -1, 1441])
def test_invalid_age_limit_fails_before_accepting_data(age):
    """Reject bounds outside the retained query window instead of treating them as healthy."""
    with pytest.raises(ValueError):
        freshness_problems("", SOURCES, now=NOW, max_age_minutes=age)


def test_watchdog_reports_query_failure(watchdog, monkeypatch):
    """An unavailable approved-field query cannot reuse a passing aggregate result."""
    monkeypatch.setenv("INGEST_BUCKETS", "ihv")
    monkeypatch.setattr(
        watchdog,
        "api",
        Mock(
            side_effect=[
                {"orgs": [{"id": "org", "name": watchdog.ORG}]},
                {"buckets": [{"name": "ihv"}]},
            ]
        ),
    )
    monkeypatch.setattr(watchdog, "flux", Mock(side_effect=OSError("query unavailable")))
    watchdog.check_ingest()
    assert watchdog.problems == ["ingest check failed: query unavailable"]


@pytest.mark.parametrize(
    "arrival_offset,healthy", [(1, True), (3, False), (-14398, True), (-14399, False)]
)
def test_watchdog_evaluates_fields_after_query_response(
    watchdog, monkeypatch, arrival_offset, healthy
):
    """Accept in-flight arrivals and assess future and age bounds at response time."""
    monkeypatch.setenv("INGEST_BUCKETS", "ihv")
    monkeypatch.setattr(watchdog, "active_fields", lambda: SOURCES)
    monkeypatch.setattr(watchdog, "INGEST_MAX_AGE_MIN", 240)
    monkeypatch.setattr(
        watchdog,
        "api",
        Mock(
            side_effect=[
                {"orgs": [{"id": "org", "name": watchdog.ORG}]},
                {"buckets": [{"name": "ihv"}]},
            ]
        ),
    )
    observed = NOW
    clock = Mock()
    clock.now.side_effect = lambda tz: observed
    monkeypatch.setattr(watchdog, "datetime", clock)

    def query_response(host, query):
        """Advance the response clock while retaining the actual source timestamps."""
        nonlocal observed
        observed = NOW + timedelta(seconds=2)
        stamp = (NOW + timedelta(seconds=arrival_offset)).isoformat()
        return response([("first", "temperature", stamp), ("second", "humidity", stamp)])

    monkeypatch.setattr(watchdog, "flux", query_response)
    watchdog.check_ingest()
    assert bool(watchdog.notes) is healthy
    assert bool(watchdog.problems) is not healthy
