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

from ingestion.media.gps_evidence.summary import gps_file_summary
from ingestion.gps.gps_coordinates import coerce_nonzero_gps_point
from ingestion.storage.s3_media_objects import S3MediaObject
from ingestion.intake.unsorted_intake_set_record_analysis import analyze_set_record
from ingestion.media.media_set_record_options import SetRecordOptions

PACIFIC = ZoneInfo("America/Los_Angeles")
MAX_MATCH_SECONDS = 60.0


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
    Inferred coordinates and source object identity stay in each file.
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
        changed = False
        for file in files:
            if file.get("role") != "media":
                continue
            if any(
                file.get(key, {}).get("point_count", 0)
                for key in (
                    "embedded_gps_metadata",
                    "sidecar_gps_metadata",
                    "inferred_gps_metadata",
                )
            ):
                continue
            capture = _capture_time(file, files)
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
        output.append(record)
    return output


def _timestamp(value: Any, *, allow_local: bool = False) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        if not allow_local:
            return None
        parsed = parsed.replace(tzinfo=PACIFIC)
    return parsed.astimezone(timezone.utc)


def _capture_time(
    file: Mapping[str, Any], files: Sequence[Mapping[str, Any]]
) -> datetime | None:
    embedded = _timestamp(
        file.get("embedded_gps_metadata", {}).get("capture_datetime"), allow_local=True
    )
    if embedded and file.get("media_kind") != "video":
        return embedded
    # XMP keeps capture time even when an exported video has a later container time.
    stem = str(Path(str(file.get("key", ""))).with_suffix(""))
    for sidecar in files:
        if str(Path(str(sidecar.get("key", ""))).with_suffix("")) == stem:
            capture = _timestamp(
                sidecar.get("xmp_capture_metadata", {}).get("capture_datetime"),
                allow_local=True,
            )
            if capture:
                return capture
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
    candidates = []
    for track in tracks:
        times = track.timestamps
        if not times[0] <= capture <= times[-1]:
            continue
        index = bisect_left(times, capture)
        offsets = {max(0, index - 1), min(index, len(times) - 1)}
        offsets = {
            candidate
            for offset in offsets
            for candidate in range(
                bisect_left(times, times[offset]), bisect_right(times, times[offset])
            )
        }
        for offset in offsets:
            delta = abs((times[offset] - capture).total_seconds())
            if delta <= MAX_MATCH_SECONDS:
                candidates.append({**track.samples[offset][1], "delta_seconds": delta})
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (item["delta_seconds"], item["source_key"], item["timestamp"])
    )
    closest = candidates[0]
    if any(
        c["delta_seconds"] == closest["delta_seconds"]
        and c["point"] != closest["point"]
        and (
            c["source_key"] != closest["source_key"] or c["timestamp"] == closest["timestamp"]
        )
        for c in candidates[1:]
    ):
        return None
    return closest
