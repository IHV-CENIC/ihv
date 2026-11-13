"""Keep lens pairs and recording breaks distinct in same-day I360 capture plans."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import PurePosixPath
import re
from typing import Any

from common.geographic_distance import haversine_distance
from common.numeric_values import finite_float


def i360_clips(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Collapse native lens pairs and retain independent GPS endpoints and times.

    Use only timestamped native GPS for continuity timing. Missing timing stays unresolved.
    Keep every original object key. Do not synthesize a continuous video timeline.
    """
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for file in files:
        path = PurePosixPath(str(file.get("key") or ""))
        if file.get("role") != "media" or path.suffix.lower() not in {".insv", ".mp4", ".mov"}:
            continue
        # Match the existing Media SDK stitcher's dual-lens grouping.
        stem = re.sub(r"(^|[_-])(?:00|10)(?=([_-]|$))", r"\1lens", path.stem, count=1)
        groups.setdefault(str(path.parent / stem), []).append(file)
    clips = []
    for clip_id, members in sorted(groups.items()):
        tracks = []
        for file in members:
            metadata = file.get("embedded_gps_metadata") or {}
            samples = []
            for sample in metadata.get("gps_samples", []):
                when, point = _time(sample.get("timestamp")), _point(sample.get("point"))
                if when is not None and point is not None:
                    samples.append((when, point))
            samples.sort(key=lambda sample: sample[0])
            if samples:
                tracks.append(
                    {
                        "start_time": samples[0][0].isoformat(),
                        "end_time": samples[-1][0].isoformat(),
                        "start_point": samples[0][1],
                        "end_point": samples[-1][1],
                    }
                )
        unique = {str(track) for track in tracks}
        track = tracks[0] if len(unique) == 1 else {}
        clips.append(
            {
                "clip_id": clip_id,
                "object_keys": sorted(str(file["key"]) for file in members),
                **track,
                "status": "timed_track" if track else "missing_or_conflicting_timed_track",
            }
        )
    return clips


def build_i360_continuity(clips: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Propose time-ordered joins within 20 meters and one hour.

    Retain all clips in the reconstruction even when no join is supported.
    Nearest unambiguous successors form chains. Branches require review.
    """
    timed = sorted(
        (clip for clip in clips if clip.get("status") == "timed_track"),
        key=lambda clip: (clip["start_time"], clip["clip_id"]),
    )
    possible = []
    for first in timed:
        for second in timed:
            end, start = _time(first["end_time"]), _time(second["start_time"])
            if end is None or start is None or first["clip_id"] == second["clip_id"]:
                continue
            gap = (start - end).total_seconds()
            if not 0 <= gap <= 3600:
                continue
            a, b = first["end_point"], second["start_point"]
            distance = haversine_distance(a[1], a[0], b[1], b[0], unit="m")
            if distance <= 20:
                possible.append(
                    {
                        "from_clip": first["clip_id"],
                        "to_clip": second["clip_id"],
                        "distance_m": round(distance, 3),
                        "gap_seconds": gap,
                    }
                )
    joins = []
    for edge in possible:
        ambiguous = any(
            other != edge
            and (
                other["from_clip"] == edge["from_clip"] or other["to_clip"] == edge["to_clip"]
            )
            for other in possible
        )
        joins.append(
            {**edge, "status": "needs_branch_review" if ambiguous else "proposed_continuation"}
        )
    return {
        "clips": list(clips),
        "joins": joins,
        "policy": {
            "max_endpoint_distance_m": 20,
            "max_gap_seconds": 3600,
            "preserve_recording_breaks": True,
            "visual_alignment_required": True,
        },
    }


def _time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    lon = finite_float(value[0], minimum=-180, maximum=180)
    lat = finite_float(value[1], minimum=-90, maximum=90)
    return [lon, lat] if lon is not None and lat is not None and (lon or lat) else None


__all__ = ["i360_clips", "build_i360_continuity"]
