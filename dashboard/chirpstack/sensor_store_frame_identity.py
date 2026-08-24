"""Match retained LoRaWAN frame identities across sensor-store timestamps."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone


MATCH_TOLERANCE_MS = 5 * 60 * 1_000


@dataclass(frozen=True, order=True)
class FrameIdentity:
    """Identify one retained frame by sink timestamp and LoRaWAN frame counter."""

    timestamp_ms: int
    frame_counter: int


def match_frame_identities(
    thingsboard: Sequence[FrameIdentity],
    postgres: Sequence[FrameIdentity],
    *,
    tolerance_ms: int = MATCH_TOLERANCE_MS,
) -> tuple[
    list[tuple[FrameIdentity, FrameIdentity]],
    list[FrameIdentity],
    list[FrameIdentity],
]:
    """Match same-counter frames within a bounded timestamp tolerance.

    Frame counters may repeat after a device reset, so matches use the nearest unused
    same-counter candidate rather than treating the counter as globally unique.
    """

    if tolerance_ms < 0:
        raise ValueError("frame match tolerance must be non-negative")
    by_counter: dict[int, list[tuple[int, int, FrameIdentity]]] = defaultdict(list)
    for index, frame in enumerate(postgres):
        by_counter[frame.frame_counter].append((frame.timestamp_ms, index, frame))
    for candidates in by_counter.values():
        candidates.sort()

    used: set[int] = set()
    matched: list[tuple[FrameIdentity, FrameIdentity]] = []
    missing_postgres: list[FrameIdentity] = []
    for source in sorted(thingsboard):
        candidates = by_counter.get(source.frame_counter, [])
        insertion = bisect_left(candidates, (source.timestamp_ms, -1, source))
        nearest: tuple[int, int, FrameIdentity] | None = None
        for offset in range(len(candidates)):
            indexes = (insertion - 1 - offset, insertion + offset)
            found_within_boundary = False
            for candidate_index in indexes:
                if candidate_index < 0 or candidate_index >= len(candidates):
                    continue
                timestamp_ms, global_index, candidate = candidates[candidate_index]
                distance = abs(timestamp_ms - source.timestamp_ms)
                if distance <= tolerance_ms:
                    found_within_boundary = True
                    if global_index not in used and (
                        nearest is None or distance < abs(nearest[0] - source.timestamp_ms)
                    ):
                        nearest = (timestamp_ms, global_index, candidate)
            if nearest is not None or not found_within_boundary:
                break
        if nearest is None:
            missing_postgres.append(source)
            continue
        used.add(nearest[1])
        matched.append((source, nearest[2]))

    missing_thingsboard = [frame for index, frame in enumerate(postgres) if index not in used]
    return matched, missing_postgres, missing_thingsboard


def frame_identity_record(frame: FrameIdentity) -> dict[str, int | str]:
    """Return one credential-free frame identity report record."""

    return {
        "timestamp_ms": frame.timestamp_ms,
        "observed_at": format_frame_timestamp(frame.timestamp_ms),
        "frame_counter": frame.frame_counter,
    }


def format_frame_timestamp(value: int) -> str:
    """Return one Unix-millisecond frame timestamp as RFC 3339 UTC text."""

    return (
        datetime.fromtimestamp(value / 1_000, timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


__all__ = [
    "FrameIdentity",
    "MATCH_TOLERANCE_MS",
    "format_frame_timestamp",
    "frame_identity_record",
    "match_frame_identities",
]
