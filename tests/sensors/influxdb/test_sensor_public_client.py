"""Verify public notebook requests and exported fields across a real HTTP boundary."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.influxdb.public_client import load_public_readings
from tests.support.http_server_support import serving


@contextmanager
def anonymous_api(extra_field=False, metadata=False, timestamps=None, depth=False):
    """Serve two pages of fixed public values and retain request headers for assertions.

    Each page has the shape of the real API: the source, the echoed selection, and a next
    offset of ``offset + limit`` until the last page.
    """
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = parse_qs(urlsplit(self.path).query)
            requests.append((self.path, dict(self.headers)))
            offset = int(query.get("offset", ["0"])[0])
            limit = int(query["limit"][0])
            page = 0 if offset == 0 else 1
            row = {
                "time": (
                    timestamps[page]
                    if timestamps is not None
                    else "2026-10-30T00:00:00.123456789Z"
                ),
                "sensor": "sensor-" + "a" * 24,
                "measurement": "temperature",
                "value": 12.5 + page,
            }
            if metadata:
                row.update(
                    {
                        "device_name": "EM500-CO2-915M-1",
                        "dev_eui": "24e124126f015410",
                        "block": "P",
                        "label": "CO₂ Sensor - P",
                        "slope": "upslope",
                        "fix": "RtkFix",
                        "description": "CO₂ sensor",
                        "application_name": "EM500-CO2-915M",
                        "latitude": 38.461576282,
                        "longitude": -122.898458759,
                        "altitude_asl_m": 40.171,
                    }
                )
            if depth:
                row["depth_cm"] = 45.72 if page == 0 else None
            if extra_field:
                row["raw_payload"] = "must-not-leave-api-contract"
            payload = {
                "source": "influxdb-standby",
                "start": query["start"][0],
                "stop": query["stop"][0],
                "measurement": "temperature",
                "limit": limit,
                "offset": offset,
                "next_offset": limit if page == 0 else None,
                "readings": [row],
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        yield f"http://127.0.0.1:{server.server_port}/anonymous/v1", requests


def test_public_reader_has_no_credentials_or_private_fields(monkeypatch):
    """A personal token in the kernel must never be sent by the public reader."""
    monkeypatch.setenv("INFLUXDB_TOKEN", "private-token-not-for-public-client")
    with anonymous_api() as (url, requests):
        frame = load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            base_url=url,
        )
    assert list(frame.columns) == ["time", "sensor", "measurement", "value"]
    assert frame["value"].tolist() == [12.5, 13.5]
    assert frame.iloc[0]["time"].isoformat() == "2026-10-30T00:00:00.123456789+00:00"
    assert len(requests) == 2
    for path, headers in requests:
        assert urlsplit(path).path == "/anonymous/v1/readings"
        assert not any(name.lower() == "authorization" for name in headers)
        assert set(parse_qs(urlsplit(path).query)) == {
            "measurement",
            "start",
            "stop",
            "limit",
            "offset",
        }


@pytest.mark.parametrize(
    "timestamps, expected",
    [
        (
            ("2026-10-30T00:00:00Z", "2026-10-30T00:00:01.123456789Z"),
            ("2026-10-30T00:00:00+00:00", "2026-10-30T00:00:01.123456789+00:00"),
        ),
        (
            ("2026-10-30T00:00:01.123456789Z", "2026-10-30T00:00:00Z"),
            ("2026-10-30T00:00:00+00:00", "2026-10-30T00:00:01.123456789+00:00"),
        ),
        (
            ("2026-10-30T00:00:00.123456Z", "2026-10-30T00:00:01.123456789Z"),
            (
                "2026-10-30T00:00:00.123456+00:00",
                "2026-10-30T00:00:01.123456789+00:00",
            ),
        ),
    ],
)
def test_public_reader_preserves_mixed_timestamp_precision(timestamps, expected):
    """Retain exact UTC instants and sorted values across differently formatted pages."""
    with anonymous_api(timestamps=timestamps) as (url, requests):
        frame = load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            base_url=url,
        )
    assert tuple(value.isoformat() for value in frame.time) == expected
    expected_values = [13.5, 12.5] if timestamps[0] > timestamps[1] else [12.5, 13.5]
    assert frame.value.tolist() == expected_values
    assert len(requests) == 2


def test_public_reader_rejects_extra_private_metadata():
    """Fail closed if the backend contract returns unapproved fields."""
    with (
        anonymous_api(extra_field=True) as (url, _),
        pytest.raises(ValueError, match="public"),
    ):
        load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            base_url=url,
        )


def test_public_reader_rejects_unbounded_window_before_network():
    """A notebook must respect the server's documented maximum time window."""
    with pytest.raises(ValueError, match="31"):
        load_public_readings(
            ("temperature",), start="2026-01-01T00:00:00Z", stop="2026-10-31T00:00:00Z"
        )


def test_sanitized_csv_remains_usable_by_offline_analysis(tmp_path):
    """Analyze public aliases and numeric values without inventing private metadata."""
    from sensors.influxdb import sensor_csv_analysis as analysis
    from sensors.influxdb.sensor_csv_decoding import decode_observations

    path = tmp_path / "public.csv"
    path.write_text(
        "time,sensor,measurement,value\n2026-10-30T00:00:00.123456789Z,sensor-"
        + "a" * 24
        + ",temperature,12.5\n"
    )
    raw = analysis.scan_sensor_csv(path)
    selected = analysis.select_sensor_rows(
        raw, analysis.CsvSelection(start="2026-10-30T00:00:00Z", stop="2026-10-31T00:00:00Z")
    )
    result = decode_observations(selected).collect()
    assert result["accepted_value"].to_list() == [12.5]
    assert result["device_name"].to_list() == ["sensor-" + "a" * 24]
    assert result["block"].to_list() == [""]


@pytest.mark.parametrize("metadata", [True, False])
def test_public_reader_exports_metadata_when_requested(metadata):
    """Export approved metadata and retain nullable columns when metadata is absent."""
    with anonymous_api(metadata=metadata) as (url, requests):
        frame = load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            include_metadata=True,
            base_url=url,
        )
    assert len(frame.columns) == 15
    assert frame["value"].tolist() == [12.5, 13.5]
    if metadata:
        assert frame["device_name"].tolist() == ["EM500-CO2-915M-1"] * 2
        assert frame["dev_eui"].tolist() == ["24e124126f015410"] * 2
        assert frame["altitude_asl_m"].tolist() == [40.171] * 2
    else:
        assert frame["device_name"].isna().all()
    assert all(
        parse_qs(urlsplit(path).query)["include_metadata"] == ["true"] for path, _ in requests
    )


def test_public_reader_requests_and_keeps_probe_depths():
    """Request depth_cm only when asked, and keep it as the last column with its nulls."""
    with anonymous_api(depth=True) as (url, requests):
        frame = load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            include_depth=True,
            base_url=url,
        )
    assert list(frame.columns)[-1] == "depth_cm"
    assert frame["depth_cm"].iloc[0] == 45.72
    assert frame["depth_cm"].isna().iloc[1]
    assert all(
        parse_qs(urlsplit(path).query)["include_depth"] == ["true"] for path, _ in requests
    )
    with anonymous_api() as (url, requests):
        load_public_readings(
            ("temperature",),
            start="2026-10-30T00:00:00Z",
            stop="2026-10-31T00:00:00Z",
            base_url=url,
        )
    assert all("include_depth" not in path for path, _ in requests)
