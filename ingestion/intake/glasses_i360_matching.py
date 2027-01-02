"""Match glasses capture times to overlapping, timestamped I360 GPS tracks."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from common.values.geographic_distance import haversine_distance
from ingestion.media.gps_evidence.summary import gps_file_summary
from ingestion.gps.gps_coordinates import coerce_nonzero_gps_point
from ingestion.storage.s3_media_objects import S3MediaObject
from ingestion.intake.unsorted.set_record_analysis import analyze_set_record
from ingestion.media.media_set_record_options import SetRecordOptions

PACIFIC = ZoneInfo("America/Los_Angeles")
MAX_MATCH_SECONDS = 60.0
# Walking for the full match window covers about 85 m. Two GPS fixes add their own error.
MAX_CONFLICT_METERS = 150.0
NATIVE_GPS_KEYS = ("embedded_gps_metadata", "sidecar_gps_metadata")


@dataclass(frozen=True)
class _GpsTrack:
    """Keep ordered sample times and provenance in one immutable sequence."""

    samples: tuple[tuple[datetime, dict[str, Any]], ...]

    @cached_property
    def timestamps(self) -> tuple[datetime, ...]:
        return tuple(sample[0] for sample in self.samples)


def match_glasses_to_i360(
    sets: Sequence[Mapping[str, Any]],
    *,
    options: SetRecordOptions,
    reference_files: Sequence[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """Reanalyze GPS-less glasses files using the closest overlapping I360 sample.

    Native GPS remains authoritative. Matches require capture timestamps, a source track
    spanning that instant, and a sample within 60 seconds. Same-track distance ties use
    the earlier sample. Conflicting equal-time positions remain unresolved.
    Inferred coordinates and source object identity stay in each file. When every native
    point is more than 150 m from the time-matched sample, the file keeps its native GPS,
    records the conflict, and sends its set to review.
    """

    tracks = _tracks(
        [
            *(f for s in sets for f in s.get("files", []) if isinstance(f, Mapping)),
            *reference_files,
        ]
    )
    output: list[dict[str, Any]] = []
    for source_record in sets:
        if source_record.get("sorting_candidate", {}).get("source") != "glasses":
            output.append(dict(source_record))
            continue
        record = deepcopy(dict(source_record))
        files = record.get("files", [])
        sidecar_times = _sidecar_times(files)
        changed = False
        conflicts: list[str] = []
        for file in files:
            if file.get("role") != "media":
                continue
            if any(file.get(key, {}).get("point_count", 0) for key in NATIVE_GPS_KEYS):
                native = _native_points(file)
                conflict = (
                    _native_conflict(file, sidecar_times, native, tracks) if native else None
                )
                if conflict is not None:
                    file["i360_gps_conflict"] = conflict
                    name = file.get("file_name") or Path(str(file.get("key", ""))).name
                    conflicts.append(
                        f"native GPS of {name} is {conflict['distance_meters']:.0f} m "
                        "from the time-matched I360 sample"
                    )
                continue
            if file.get("inferred_gps_metadata", {}).get("point_count", 0):
                continue
            capture = _capture_time(file, sidecar_times)
            if capture is None:
                continue
            match = _nearest(capture, tracks)
            if match is None:
                continue
            metadata = gps_file_summary([tuple(match["point"])], parsed=True)
            metadata["points"] = [match["point"]]
            metadata["provenance"] = {
                **match,
                "method": "nearest_i360_timestamp",
                "capture_timestamp": capture.isoformat(),
                "max_delta_seconds": MAX_MATCH_SECONDS,
            }
            file["inferred_gps_metadata"] = metadata
            changed = True
        if changed:
            members = [
                S3MediaObject(
                    bucket=record["bucket"],
                    key=f["key"],
                    relative_path=f["relative_path"],
                    size=f["size"],
                    last_modified=f.get("last_modified"),
                    etag=f.get("etag"),
                )
                for f in files
            ]
            analysis = analyze_set_record(
                record["bucket"], record["relative_set_path"], members, files, options=options
            )
            record.update(
                set_id=analysis.set_id,
                classification=analysis.classification,
                extracted_metadata=analysis.extracted_metadata,
                sorting_candidate=analysis.sorting_candidate,
            )
        if conflicts:
            candidate = dict(record.get("sorting_candidate") or {})
            reasons = list(candidate.get("reasons") or [])
            candidate["reasons"] = reasons + [r for r in conflicts if r not in reasons]
            candidate["status"] = "needs_review"
            record["sorting_candidate"] = candidate
        output.append(record)
    return output


def _native_points(file: Mapping[str, Any]) -> list[list[float]]:
    points = []
    for key in NATIVE_GPS_KEYS:
        metadata = file.get(key) or {}
        if not metadata.get("point_count", 0):
            continue
        for value in metadata.get("points") or []:
            point = (
                coerce_nonzero_gps_point(*value)
                if isinstance(value, (list, tuple)) and len(value) == 2
                else None
            )
            if isinstance(point, (list, tuple)) and len(point) == 2:
                points.append([float(point[0]), float(point[1])])
    return points


def _native_conflict(
    file: Mapping[str, Any],
    sidecar_times: Mapping[Path, datetime],
    native: Sequence[Sequence[float]],
    tracks: list[_GpsTrack],
) -> dict[str, Any] | None:
    """Return the time-matched I360 sample when every native point is far from it."""

    capture = _capture_time(file, sidecar_times)
    if capture is None:
        return None
    match = _nearest(capture, tracks)
    if match is None:
        return None
    longitude, latitude = match["point"]
    distances = [
        haversine_distance(point[1], point[0], latitude, longitude, unit="m")
        for point in native
    ]
    nearest = min(range(len(distances)), key=distances.__getitem__)
    if distances[nearest] <= MAX_CONFLICT_METERS:
        return None
    return {
        **match,
        "native_point": list(native[nearest]),
        "distance_meters": round(distances[nearest], 1),
        "max_distance_meters": MAX_CONFLICT_METERS,
        "capture_timestamp": capture.isoformat(),
        "method": "nearest_i360_timestamp",
    }


def _timestamp(value: Any, *, allow_local: bool = False) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        if not allow_local:
            return None
        parsed = parsed.replace(tzinfo=PACIFIC)
    return parsed.astimezone(timezone.utc)


def _sidecar_times(files: Sequence[Mapping[str, Any]]) -> dict[Path, datetime]:
    """Keep the first valid XMP timestamp for each path without its extension."""
    times: dict[Path, datetime] = {}
    for file in files:
        capture = _timestamp(
            file.get("xmp_capture_metadata", {}).get("capture_datetime"), allow_local=True
        )
        if capture:
            times.setdefault(Path(str(file.get("key", ""))).with_suffix(""), capture)
    return times


def _capture_time(
    file: Mapping[str, Any], sidecar_times: Mapping[Path, datetime]
) -> datetime | None:
    """Prefer embedded photo times and XMP video times before the filename."""
    embedded = _timestamp(
        file.get("embedded_gps_metadata", {}).get("capture_datetime"), allow_local=True
    )
    if embedded and file.get("media_kind") != "video":
        return embedded
    # XMP keeps capture time even when an exported video has a later container time.
    stem = Path(str(file.get("key", ""))).with_suffix("")
    if stem in sidecar_times:
        return sidecar_times[stem]
    if embedded:
        return embedded
    filename = file.get("filename_metadata", {})
    date, time = filename.get("date_token"), filename.get("time_token")
    if date and time:
        try:
            return (
                datetime.strptime(f"{date}{time}", "%Y%m%d%H%M%S")
                .replace(tzinfo=PACIFIC)
                .astimezone(timezone.utc)
            )
        except ValueError:
            pass
    return None


def _tracks(
    files: Sequence[Mapping[str, Any]],
) -> list[_GpsTrack]:
    tracks = []
    seen = set()
    identities: dict[str, tuple[Any, Any]] = {}
    for file in files:
        key = str(file.get("key", ""))
        if not key.lower().endswith(".insv") or key in seen:
            continue
        identity = (file.get("etag"), file.get("size"))
        if identities.setdefault(key, identity) != identity:
            continue
        samples = []
        for sample in file.get("embedded_gps_metadata", {}).get("gps_samples", []):
            timestamp = _timestamp(sample.get("timestamp"))
            value = sample.get("point")
            point = (
                coerce_nonzero_gps_point(*value)
                if isinstance(value, (list, tuple)) and len(value) == 2
                else None
            )
            if timestamp is not None and isinstance(point, (list, tuple)) and len(point) == 2:
                samples.append(
                    (
                        timestamp,
                        {
                            "timestamp": timestamp.isoformat(),
                            "point": list(point),
                            "source_key": key,
                            "source_etag": file.get("etag"),
                        },
                    )
                )
        samples.sort(key=lambda sample: sample[0])
        if samples:
            seen.add(key)
            tracks.append(_GpsTrack(tuple(samples)))
    return tracks


def _nearest(capture: datetime, tracks: list[_GpsTrack]) -> dict[str, Any] | None:
    """Keep all ties at the minimum distance so conflicting positions stay visible."""
    candidates: list[dict[str, Any]] = []
    best = MAX_MATCH_SECONDS
    for track in tracks:
        times = track.timestamps
        if not times[0] <= capture <= times[-1]:
            continue
        index = bisect_left(times, capture)
        # An exact match outranks every earlier timestamp on this track.
        start = index if times[index] == capture else bisect_left(times, times[index - 1])
        stop = bisect_right(times, times[index])
        for offset in range(start, stop):
            delta = abs((times[offset] - capture).total_seconds())
            if delta < best:
                candidates.clear()
                best = delta
            if delta == best:
                candidates.append(track.samples[offset][1])
    if not candidates:
        return None
    closest = min(candidates, key=lambda item: (item["source_key"], item["timestamp"]))
    if any(
        c["point"] != closest["point"]
        and (
            c["source_key"] != closest["source_key"] or c["timestamp"] == closest["timestamp"]
        )
        for c in candidates
    ):
        return None
    return {**closest, "delta_seconds": best}
