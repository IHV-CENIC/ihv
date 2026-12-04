"""Exercise anonymous query privacy, pagination, failure isolation, and admission."""

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

import pytest

from sensors.influxdb.public_api import query as public_query
from sensors.influxdb.public_api.query import Selection, public_rows
from sensors.influxdb.public_api.server import PublicAPI, handler_for

METADATA_FIELDS = {
    "device_name",
    "dev_eui",
    "block",
    "label",
    "slope",
    "fix",
    "description",
    "application_name",
    "latitude",
    "longitude",
    "altitude_asl_m",
}

DISPLAY_FIELDS = ("device_name", "block", "label")
INVENTORY = json.loads(
    (Path(__file__).parents[2] / "sensors/data/device_block_map.json").read_text()
)["by_dev_eui"]

NOW = datetime(2026, 9, 17, tzinfo=timezone.utc)
CSV = (
    ",result,table,_time,_value,dev_eui,device_name,secret\n"
    ",,0,2026-09-16T01:00:00Z,23.5,private-eui,private-name,private-token\n"
)


def test_public_schema_does_not_copy_upstream_tags() -> None:
    """Even unexpected upstream tags cannot enter the public JSON schema."""
    result = public_rows(CSV, Selection.parse("", NOW), b"a" * 32)
    encoded = json.dumps(result)
    assert not any(
        value in encoded for value in ("private-eui", "private-name", "private-token")
    )
    row = result["readings"][0]
    assert set(row) == {"time", "sensor", "measurement", "value"}
    assert row["value"] == 23.5
    assert (
        row["sensor"]
        == public_rows(CSV, Selection.parse("", NOW), b"a" * 32)["readings"][0]["sensor"]
    )
    assert (
        row["sensor"]
        != public_rows(CSV, Selection.parse("", NOW), b"b" * 32)["readings"][0]["sensor"]
    )


@pytest.mark.parametrize(
    "query",
    [
        'query=from(bucket:"private")',
        "measurement=dev_eui",
        "measurement=temperature&measurement=co2",
        "bucket=secret",
        "columns=dev_eui",
        "start=2020-01-01T00:00:00Z",
        "limit=50001",
        "offset=-1",
        "start=2026-09-16",
        "stop=oops",
    ],
)
def test_cannot_supply_flux_or_private_fields(query: str) -> None:
    """Untrusted parameters cannot alter the source, schema, or query program."""
    with pytest.raises(ValueError):
        Selection.parse(query, NOW)


def test_pagination_uses_one_global_sorted_table() -> None:
    """Return a continuation only when an extra row proves more results exist."""
    selection = Selection.parse("limit=1&offset=5", NOW)
    assert (
        selection.flux().index("|> group()")
        < selection.flux().index("|> sort(")
        < selection.flux().index("|> limit(")
    )
    assert "limit(n: 2, offset: 5)" in selection.flux()
    result = public_rows(
        CSV + ",,0,2026-09-16T02:00:00Z,24,private-eui,x,y\n", selection, b"a" * 32
    )
    assert len(result["readings"]) == 1
    assert result["next_offset"] == 6
    assert public_rows(CSV, selection, b"a" * 32)["next_offset"] is None


@pytest.mark.parametrize("value", ["NaN", "Infinity", "private-eui"])
def test_reject_non_numeric_or_non_finite_values(value: str) -> None:
    """A numeric measurement cannot carry arbitrary strings to the caller."""
    with pytest.raises(ValueError):
        public_rows(CSV.replace("23.5", value), Selection.parse("", NOW), b"a" * 32)


def test_upstream_errors_are_redacted_and_slots_released(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed standby does not leak its exception or block all future requests."""
    api = PublicAPI("secret", b"a" * 32, concurrency=1)

    def fail(_selection: Selection) -> dict:
        raise ValueError("private token and uid")

    monkeypatch.setattr(api, "query", fail)
    status, body = api.get("/anonymous/v1/readings")
    assert status == 502 and "private" not in json.dumps(body)
    assert api.slots.acquire(blocking=False)
    api.slots.release()


def test_rate_and_concurrency_rejections_are_measurable() -> None:
    """Both admission controls return 429 without invoking the standby."""
    api = PublicAPI("secret", b"a" * 32, rate=0.001, burst=1)
    assert api.get("/anonymous/v1/measurements")[0] == 200
    assert api.get("/anonymous/v1/measurements")[0] == 429
    api.record(429)
    assert b'status="429"} 1' in api.metrics()
    busy = PublicAPI("secret", b"a" * 32, concurrency=1)
    busy.slots.acquire()
    assert busy.get("/anonymous/v1/readings")[0] == 429
    busy.slots.release()


def test_http_mutations_and_raw_queries_are_rejected() -> None:
    """Exercise the real HTTP handler without connecting to any database."""
    api = PublicAPI("secret", b"a" * 32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(api))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            with pytest.raises(HTTPError) as caught:
                urlopen(Request(base + "/anonymous/v1/readings", method=method), timeout=2)
            assert caught.value.code == 405
            caught.value.close()
        with urlopen(base + "/anonymous/v1/measurements", timeout=2) as response:
            assert response.status == 200
            assert response.headers["Access-Control-Allow-Origin"] == "*"
        with pytest.raises(HTTPError) as caught:
            urlopen(base + "/anonymous/v1/readings?query=secret", timeout=2)
        assert caught.value.code == 400
        caught.value.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_source_nanoseconds_are_preserved() -> None:
    """Do not round timestamp precision when constructing public JSON."""
    raw = CSV.replace("01:00:00Z", "01:00:00.123456789Z")
    assert public_rows(raw, Selection.parse("", NOW), b"a" * 32)["readings"][0][
        "time"
    ].endswith(".123456789Z")


@pytest.mark.parametrize("status", [200, 302, 403, 500])
def test_upstream_transport_does_not_follow_redirects_or_leak_errors(status: int) -> None:
    """Run a real upstream HTTP fixture for success, redirect, and error paths."""
    from http.server import BaseHTTPRequestHandler

    calls = []

    class Upstream(BaseHTTPRequestHandler):
        """Emulate the standby without using any live credentials."""

        def log_message(self, format: str, *args: object) -> None:
            """Keep test output free of request bodies."""

        def do_POST(self) -> None:
            """Return only the selected response, recording requested paths."""
            calls.append(self.path)
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert 'from(bucket: "ihv")' in request["query"]
            assert self.headers["Authorization"] == "Token test-read-token"
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/leak")
            self.end_headers()
            self.wfile.write(
                CSV.replace("private-eui", "24e124126f015410").encode()
                if status == 200
                else b"private-uid private-token"
            )

        do_GET = do_POST

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    try:
        api = PublicAPI(
            "test-read-token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}"
        )
        code, body = api.get("/anonymous/v1/readings?include_metadata=true")
        assert code == (200 if status == 200 else 502)
        if status == 200:
            assert body["readings"][0]["device_name"] == "EM500-CO2-915M-1"
            assert body["readings"][0]["altitude_asl_m"] == 40.171
        assert len(calls) == 1
        assert "private-" not in json.dumps(body)
    finally:
        upstream.shutdown()
        upstream.server_close()
        thread.join()


def test_reading_publishes_canonical_device_metadata() -> None:
    """Join the approved inventory by identity instead of trusting upstream tags."""
    raw = CSV.replace("private-eui", "24e124126f015410")
    row = public_rows(
        raw, Selection.parse("measurement=co2&include_metadata=true", NOW), b"a" * 32
    )["readings"][0]
    assert {field: row[field] for field in METADATA_FIELDS} == {
        "device_name": "EM500-CO2-915M-1",
        "dev_eui": "24e124126f015410",
        "block": "P",
        "label": "CO₂ Sensor - P",
        "slope": "upslope",
        "fix": "RtkFix",
        "description": (
            "Milesight EM500 LoRaWAN CO₂, temperature, and humidity sensor (915 MHz)"
        ),
        "application_name": "EM500-CO2-915M",
        "latitude": 38.461576282,
        "longitude": -122.898458759,
        "altitude_asl_m": 40.171,
    }
    assert row["value"] == 23.5
    assert "private-" not in json.dumps(row)


def test_registered_device_preserves_missing_inventory_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not invent coordinates or a block for a registered but unresolved sensor."""
    monkeypatch.setitem(
        public_query._DEVICE_METADATA,
        "a840410000000099",
        {
            "device_name": "Unplaced sensor",
            "block": None,
            "latitude": None,
            "longitude": None,
            "altitude_asl_m": None,
        },
    )
    raw = CSV.replace("private-eui", "a840410000000099")
    row = public_rows(raw, Selection.parse("include_metadata=true", NOW), b"a" * 32)[
        "readings"
    ][0]
    assert row["device_name"] == "Unplaced sensor"
    assert row["dev_eui"] == "a840410000000099"
    assert row["block"] is None
    assert row["latitude"] is None
    assert row["longitude"] is None
    assert row["altitude_asl_m"] is None


@pytest.mark.parametrize("flag", ["1", "True", "yes", "", "false&include_metadata=true"])
def test_metadata_flag_requires_one_explicit_boolean(flag: str) -> None:
    """Reject malformed or repeated metadata flags before querying the standby."""
    with pytest.raises(ValueError):
        Selection.parse("include_metadata=" + flag, NOW)


def test_unknown_identity_does_not_inherit_upstream_metadata() -> None:
    """An unmatched source identity gets nulls instead of unverified upstream tags."""
    row = public_rows(CSV, Selection.parse("include_metadata=true", NOW), b"a" * 32)[
        "readings"
    ][0]
    assert set(row) == {"time", "sensor", "measurement", "value", *METADATA_FIELDS}
    assert all(row[field] is None for field in METADATA_FIELDS)
    assert "private-" not in json.dumps(row)


def test_sensor_identities_match_reading_aliases() -> None:
    """List every inventory alias once with the display fields its readings carry."""
    status, body = PublicAPI("secret", b"a" * 32).get("/anonymous/v1/sensors")
    assert status == 200
    sensors = body["sensors"]
    aliases = [item["sensor"] for item in sensors]
    assert aliases == sorted(set(aliases))
    assert len(sensors) == len(INVENTORY)
    # DevEUIs, descriptions, and locations stay with readings only.
    assert all(set(item) == {"sensor", *DISPLAY_FIELDS} for item in sensors)
    for dev_eui in INVENTORY:
        raw = CSV.replace("private-eui", dev_eui)
        reading = public_rows(raw, Selection.parse("include_metadata=true", NOW), b"a" * 32)[
            "readings"
        ][0]
        assert {field: reading[field] for field in ("sensor", *DISPLAY_FIELDS)} in sensors
    other_key = PublicAPI("secret", b"b" * 32).get("/anonymous/v1/sensors")[1]
    assert not set(aliases) & {item["sensor"] for item in other_key["sensors"]}


def test_sensor_identities_take_no_parameters_or_standby_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The alias list comes from the packaged inventory, not from the standby."""
    api = PublicAPI("secret", b"a" * 32)

    def fail(_selection: Selection) -> dict:
        raise AssertionError("The alias list must not query the standby")

    monkeypatch.setattr(api, "query", fail)
    assert api.get("/anonymous/v1/sensors?measurement=co2")[0] == 400
    assert api.get("/anonymous/v1/sensors")[0] == 200
