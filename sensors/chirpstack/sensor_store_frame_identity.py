"""Match retained LoRaWAN frame identities across sensor-store timestamps."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from common.values.time_helpers import format_unix_timestamp_ms


MATCH_TOLERANCE_MS = 5 * 60 * 1_000


@dataclass(frozen=True, order=True)
class FrameIdentity:
    """Identify one retained frame by sink timestamp and LoRaWAN frame counter."""

    timestamp_ms: int
    frame_counter: int


class _Candidate(NamedTuple):
    """One PostgreSQL frame ordered for the nearest-timestamp search.

    The field order is the sort order, so a candidate list sorts by timestamp and
    then by original position.

    Attributes:
        timestamp_ms: Sink timestamp used for both ordering and distance.
        position: Place in the original PostgreSQL sequence. It keeps the order
            stable and identifies the frame in the used set.
        frame: The retained PostgreSQL frame identity.
    """

    timestamp_ms: int
    position: int
    frame: FrameIdentity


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

    Args:
        thingsboard: Retained ThingsBoard frame identities.
        postgres: Retained PostgreSQL frame identities.
        tolerance_ms: Largest sink timestamp distance a match may span.

    Returns:
        The matched pairs, the ThingsBoard frames with no candidate, and the
        PostgreSQL frames no source claimed.

    Raises:
        ValueError: If `tolerance_ms` is negative.
    """

    if tolerance_ms < 0:
        raise ValueError("frame match tolerance must be non-negative")
    by_counter = _candidates_by_counter(postgres)

    used: set[int] = set()
    matched: list[tuple[FrameIdentity, FrameIdentity]] = []
    missing_postgres: list[FrameIdentity] = []
    for source in sorted(thingsboard):
        nearest = _nearest_unused_candidate(
            by_counter.get(source.frame_counter, []),
            source=source,
            used=used,
            tolerance_ms=tolerance_ms,
        )
        if nearest is None:
            missing_postgres.append(source)
            continue
        used.add(nearest.position)
        matched.append((source, nearest.frame))

    missing_thingsboard = [frame for index, frame in enumerate(postgres) if index not in used]
    return matched, missing_postgres, missing_thingsboard


def _candidates_by_counter(postgres: Sequence[FrameIdentity]) -> dict[int, list[_Candidate]]:
    """Group the PostgreSQL frames by counter into sorted candidate lists.

    Args:
        postgres: Retained PostgreSQL frame identities.

    Returns:
        Candidate lists keyed by frame counter, each sorted by timestamp.
    """

    by_counter: dict[int, list[_Candidate]] = defaultdict(list)
    for index, frame in enumerate(postgres):
        by_counter[frame.frame_counter].append(_Candidate(frame.timestamp_ms, index, frame))
    for candidates in by_counter.values():
        candidates.sort()
    return by_counter


def _nearest_unused_candidate(
    candidates: Sequence[_Candidate],
    *,
    source: FrameIdentity,
    used: set[int],
    tolerance_ms: int,
) -> _Candidate | None:
    """Find the nearest unclaimed candidate within the tolerance of one source frame.

    The search walks outward from the sorted insertion point one ring at a time. A
    ring holding no candidate inside the tolerance ends the walk, because every later
    ring is further away. A ring can still hold an in-tolerance candidate another
    source already claimed, so the walk continues past it.

    Args:
        candidates: Same-counter candidates sorted by timestamp.
        source: ThingsBoard frame that needs a match.
        used: Places in the original sequence of candidates already matched.
        tolerance_ms: Largest sink timestamp distance a match may span.

    Returns:
        The nearest unclaimed candidate, or None when the tolerance holds none.
    """

    # The -1 position sorts before every real candidate at the same timestamp, so the
    # insertion point always lands on the earlier side of an exact timestamp tie.
    insertion = bisect_left(candidates, (source.timestamp_ms, -1, source))
    nearest: _Candidate | None = None
    for offset in range(len(candidates)):
        within_tolerance = False
        for candidate in _ring(candidates, insertion=insertion, offset=offset):
            distance = abs(candidate.timestamp_ms - source.timestamp_ms)
            if distance > tolerance_ms:
                continue
            within_tolerance = True
            if candidate.position in used:
                continue
            if nearest is None or distance < abs(nearest.timestamp_ms - source.timestamp_ms):
                nearest = candidate
        if nearest is not None or not within_tolerance:
            break
    return nearest


def _ring(
    candidates: Sequence[_Candidate],
    *,
    insertion: int,
    offset: int,
) -> Iterator[_Candidate]:
    """Yield the candidates one step out from the insertion point on both sides.

    Args:
        candidates: Same-counter candidates sorted by timestamp.
        insertion: Sorted position where the source frame would be inserted.
        offset: Number of steps out from the insertion point.

    Yields:
        The earlier-side candidate and then the later-side candidate, skipping
        either one that falls outside the list.
    """

    for index in (insertion - 1 - offset, insertion + offset):
        if 0 <= index < len(candidates):
            yield candidates[index]


def frame_identity_record(frame: FrameIdentity) -> dict[str, int | str]:
    """Return one credential-free frame identity report record."""

    return {
        "timestamp_ms": frame.timestamp_ms,
        "observed_at": format_unix_timestamp_ms(frame.timestamp_ms),
        "frame_counter": frame.frame_counter,
    }


__all__ = [
    "FrameIdentity",
    "MATCH_TOLERANCE_MS",
    "frame_identity_record",
    "match_frame_identities",
]
