"""Bind the sensor-covering route intervals of each drone source to its Splat requests.

A drone route that crosses a field can record transit footage inside the field boundary, so a
drone worker must train only on the intervals whose camera looks at sensor rows. This module
reads the DJI SRT sidecar of each drone video, selects those intervals against the sensors of
the source's blocks, and stores the result on every request that uses the source.

A drone request without selected intervals gets the hold ``ROUTE_HOLD``. That covers a missing
sidecar, a block without a sensor position, a route that never looks at a sensor, and a sensor
reference that could not be read.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
import hashlib
from pathlib import PurePosixPath
from typing import Any

from common.gis.coordinate_parsing import parse_first_canonical_coordinate_pair
from ingestion.spatial.spatial_boundary_labels import canonical_block_id
from ingestion.workflows.splat_route_frames import CoveragePolicy, select_route_intervals

ROUTE_HOLD = "route_intervals_required"
SidecarReader = Callable[[str, str], bytes | None]
SensorLoader = Callable[[], Mapping[str, list[dict[str, Any]]] | None]


def sensors_by_block(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group PostGIS sensor rows by canonical block.

    Args:
        rows: Sensor rows of ``load_postgis_reference``, with ``device_name``, ``block`` and a
            canonical ``postgis_coords`` pair.

    Returns:
        The sensors of each block, with ``sensor_id``, ``latitude`` and ``longitude``. A row
        without a block or a position is left out.
    """
    blocks: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        block = canonical_block_id(str(row.get("block") or ""))
        position = parse_first_canonical_coordinate_pair(row.get("postgis_coords"))
        if block and position:
            blocks.setdefault(block, []).append(
                {
                    "sensor_id": str(row["device_name"]),
                    "latitude": position[0],
                    "longitude": position[1],
                }
            )
    return blocks


def sidecar_key(video_key: str) -> str | None:
    """Return the SRT sidecar key of a DJI MP4 video, or None for another file type."""
    path = PurePosixPath(video_key)
    return str(path.with_suffix(".SRT")) if path.suffix.lower() == ".mp4" else None


def bind_route_intervals(
    report: Mapping[str, Any],
    *,
    read_sidecar: SidecarReader,
    load_sensors: SensorLoader,
    policy: CoveragePolicy | None = None,
) -> None:
    """Store the route intervals of each drone source on the requests that use it.

    Args:
        report: Reconstruction report of ``build_splat_reconstruction_requests``. Each request
            with a drone input gets ``route_intervals``, keyed by source version.
        read_sidecar: Returns the bytes of one object by bucket and key, or None when the
            object does not exist. It runs once for each sidecar of each drone source, and
            only one source's sidecars stay in memory.
        load_sensors: Returns the sensors of each canonical block, or None when the sensor
            reference could not be read. It runs once, at the first drone source.
        policy: Coverage policy of the interval selection.
    """
    policy = policy or CoveragePolicy()
    entries: dict[str, dict[str, Any]] = {}
    loaded: list[Mapping[str, list[dict[str, Any]]] | None] = []

    def entry(source: Mapping[str, Any]) -> dict[str, Any]:
        memberships = source.get("block_memberships") or []
        blocks = sorted({str(m["block_id"]) for m in memberships if m.get("block_id")})
        result: dict[str, Any] = {"blocks": blocks, "missing_sidecars": []}
        if not loaded:
            loaded.append(load_sensors())
        sensors = loaded[0]
        if sensors is None:
            return {**result, "status": "sensor_reference_unavailable"}
        points = [sensor for block in blocks for sensor in sensors.get(block, [])]
        if not points:
            return {**result, "status": "no_sensors"}
        clips = []
        for item in source["objects"]:
            key = sidecar_key(str(item["key"]))
            if key is None:
                continue
            data = read_sidecar(str(source["bucket"]), key)
            if data is None:
                result["missing_sidecars"].append(key)
                continue
            clips.append(
                {
                    "key": key,
                    "video_key": item["key"],
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "text": data.decode("utf-8", errors="replace"),
                }
            )
        if not clips:
            return {**result, "status": "no_sidecars"}
        selection = select_route_intervals(clips, points, policy)
        status = "selected" if selection["summary"]["intervals"] else "no_covering_intervals"
        return {**result, "status": status, "report": selection}

    for request in report["requests"]:
        drones = [s for s in request["inputs"] if s["kind"] == "drone"]
        if not drones:
            continue
        for source in drones:
            if source["source_version"] not in entries:
                entries[source["source_version"]] = entry(source)
        request["route_intervals"] = {
            s["source_version"]: entries[s["source_version"]] for s in drones
        }
        if any(e["status"] != "selected" for e in request["route_intervals"].values()):
            request["holds"] = sorted({*request["holds"], ROUTE_HOLD})
            request["status"] = "blocked"
