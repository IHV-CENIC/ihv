"""Bind sensor-covering route intervals to the drone reconstruction requests."""

from __future__ import annotations

import hashlib

import pytest

from ingestion.workflows.splat_route_binding import (
    ROUTE_HOLD,
    bind_route_intervals,
    sensors_by_block,
)
from ingestion.workflows.splat_route_frames import CoveragePolicy
from tests.support.drone_srt_support import SENSOR, srt_text

VIDEO = "IHV/SORTED/B North/2026-07-23/DJI_0001_D.MP4"
SIDECAR = "IHV/SORTED/B North/2026-07-23/DJI_0001_D.SRT"
SURVEY = srt_text([(north, -35.0, 0.0) for north in range(-60, 61, 2)]).encode()
FERRY = srt_text([(north, 0.0, 0.0) for north in range(-60, 61, 2)]).encode()
POLICY = CoveragePolicy(pad_seconds=0)


def _drone(version="drone-1", block="B North", key=VIDEO):
    return {
        "source_version": version,
        "kind": "drone",
        "bucket": "ihv-cenic",
        "block_id": block,
        "block_memberships": [{"block_id": block, "basis": "canonical_path_block"}],
        "objects": [{"key": key, "size": 10, "etag": "e"}],
        "holds": [],
    }


def _request(*inputs):
    return {
        "request_id": "splat-1",
        "status": "awaiting_worker_qualification",
        "holds": [],
        "inputs": list(inputs),
    }


class Sidecars:
    """Serve sidecar bytes by bucket and key, and count the reads."""

    def __init__(self, objects):
        self.objects = objects
        self.reads = []

    def __call__(self, bucket, key):
        self.reads.append((bucket, key))
        return self.objects.get((bucket, key))


def test_each_drone_source_gets_its_selected_intervals():
    """Read each video's SRT sidecar from S3 and keep the covering intervals of its sensors."""
    request = _request(_drone())
    report = {"requests": [request]}

    bind_route_intervals(
        report,
        read_sidecar=Sidecars({("ihv-cenic", SIDECAR): SURVEY}),
        load_sensors=lambda: sensors_by_block_for([SENSOR]),
        policy=POLICY,
    )

    entry = request["route_intervals"]["drone-1"]
    assert entry["status"] == "selected"
    assert entry["blocks"] == ["B North"]
    assert entry["missing_sidecars"] == []
    clip = entry["report"]["clips"][0]
    assert clip["key"] == SIDECAR
    assert clip["video_key"] == VIDEO
    assert clip["sha256"] == hashlib.sha256(SURVEY).hexdigest()
    assert entry["report"]["summary"]["intervals"] == 1
    assert request["status"] == "awaiting_worker_qualification"
    assert request["holds"] == []


def test_a_missing_sidecar_holds_the_request():
    """Hold a request whose drone video has no SRT sidecar, and name the missing key."""
    request = _request(_drone())

    bind_route_intervals(
        {"requests": [request]},
        read_sidecar=Sidecars({}),
        load_sensors=lambda: sensors_by_block_for([SENSOR]),
        policy=POLICY,
    )

    entry = request["route_intervals"]["drone-1"]
    assert entry["status"] == "no_sidecars"
    assert entry["missing_sidecars"] == [SIDECAR]
    assert request["holds"] == [ROUTE_HOLD]
    assert request["status"] == "blocked"


def test_a_route_with_no_covering_interval_holds_the_request():
    """Hold a request when the camera never looks at a sensor of its blocks."""
    request = _request(_drone())

    bind_route_intervals(
        {"requests": [request]},
        read_sidecar=Sidecars({("ihv-cenic", SIDECAR): FERRY}),
        load_sensors=lambda: sensors_by_block_for([SENSOR]),
        policy=POLICY,
    )

    assert request["route_intervals"]["drone-1"]["status"] == "no_covering_intervals"
    assert request["status"] == "blocked"


def test_a_block_without_sensors_holds_the_request():
    """Hold a request whose blocks have no sensor position, and read no sidecar."""
    request = _request(_drone(block="Ca"))
    sidecars = Sidecars({("ihv-cenic", SIDECAR): SURVEY})

    bind_route_intervals(
        {"requests": [request]},
        read_sidecar=sidecars,
        load_sensors=lambda: sensors_by_block_for([SENSOR]),
        policy=POLICY,
    )

    assert request["route_intervals"]["drone-1"]["status"] == "no_sensors"
    assert sidecars.reads == []
    assert request["holds"] == [ROUTE_HOLD]


def test_an_unavailable_sensor_reference_holds_every_drone_request():
    """Hold drone requests and leave ground-only requests alone without a sensor reference."""
    drone = _request(_drone())
    ground = _request({"source_version": "i360-1", "kind": "i360", "objects": []})

    bind_route_intervals(
        {"requests": [drone, ground]},
        read_sidecar=Sidecars({("ihv-cenic", SIDECAR): SURVEY}),
        load_sensors=lambda: None,
        policy=POLICY,
    )

    assert drone["route_intervals"]["drone-1"]["status"] == "sensor_reference_unavailable"
    assert drone["status"] == "blocked"
    assert "route_intervals" not in ground
    assert ground["status"] == "awaiting_worker_qualification"


def test_each_sidecar_and_the_sensor_reference_are_read_once_for_all_requests():
    """Read a sidecar and the sensors once when two requests share a drone source."""
    sidecars = Sidecars({("ihv-cenic", SIDECAR): SURVEY})
    loads = []
    requests = [_request(_drone()), _request(_drone())]

    bind_route_intervals(
        {"requests": requests},
        read_sidecar=sidecars,
        load_sensors=lambda: loads.append(1) or sensors_by_block_for([SENSOR]),
        policy=POLICY,
    )

    assert sidecars.reads == [("ihv-cenic", SIDECAR)]
    assert len(loads) == 1
    assert all(r["route_intervals"]["drone-1"]["status"] == "selected" for r in requests)


def test_a_report_without_drone_sources_reads_nothing():
    """Leave a ground-only report alone without a sensor or sidecar read."""
    ground = _request({"source_version": "i360-1", "kind": "i360", "objects": []})
    sidecars = Sidecars({})

    bind_route_intervals(
        {"requests": [ground]},
        read_sidecar=sidecars,
        load_sensors=lambda: pytest.fail("the sensor reference was read"),
        policy=POLICY,
    )

    assert sidecars.reads == []
    assert "route_intervals" not in ground


def test_sensors_by_block_reads_postgis_rows():
    """Group PostGIS sensor rows by canonical block and skip rows without a position."""
    rows = [
        {
            "device_name": "B North 1",
            "block": "b-north",
            "postgis_coords": "lat=38.46, lon=-122.89",
        },
        {"device_name": "B North 2", "block": "B North", "postgis_coords": ""},
        {"device_name": "Ca 1", "block": "Ca", "postgis_coords": "lat=38.5, lon=-122.8"},
    ]

    assert sensors_by_block(rows) == {
        "B North": [{"sensor_id": "B North 1", "latitude": 38.46, "longitude": -122.89}],
        "Ca": [{"sensor_id": "Ca 1", "latitude": 38.5, "longitude": -122.8}],
    }


def sensors_by_block_for(sensors):
    """Return a B North sensor table for the given sensors."""
    return {"B North": list(sensors)}
