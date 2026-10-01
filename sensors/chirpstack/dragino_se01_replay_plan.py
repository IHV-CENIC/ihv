"""Select SE01 history in measured uplink gaps without trusting device time alone.

The planner has no sink access. It learns each device's clock drift from single-entry
history frames that follow an exact normal payload, removes inconsistent pairs, and
requires a bracketed five-minute gap before proposing a recovered observation.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from statistics import median

from sensors.chirpstack.history_recovery import decode_se01_history


SE01_DEVICES = frozenset(f"SE01-LS-{number}" for number in range(1, 5))
_NORMAL_MATCH_MS = 3_000
_NORMAL_CLEAR_MS = 30_000
_ANCHOR_BRACKET_MS = 12 * 60 * 60 * 1_000
_MAX_GAP_MS = 60 * 60 * 1_000
_CADENCE_MS = 5 * 60 * 1_000
_CADENCE_TOLERANCE_MS = 3_000
_MAX_ANCHOR_RESIDUAL_MS = 3_000
_MAX_HOLDOUT_ERROR_MS = 2_000


@dataclass(frozen=True)
class ArchiveUplink:
    """One exact retained FPort 2 or FPort 3 uplink."""

    device_name: str
    f_port: int
    event_time_ms: int
    payload: bytes
    event_id: str


@dataclass(frozen=True)
class RecoveredObservation:
    """One history candidate with an estimated, unproven sample time."""

    device_name: str
    source_event_id: str
    source_entry_index: int
    source_arrival_ms: int
    source_entry_sha256: str
    embedded_timestamp_ms: int
    estimated_timestamp_ms: int
    values: dict[str, int | float | str]
    clock_holdout_error_ms: int


@dataclass(frozen=True)
class Se01ReplayPlan:
    """Candidate writes and counts for every record kept out of canonical sinks."""

    candidates: tuple[RecoveredObservation, ...]
    held_by_reason: dict[str, int]
    clock_models: dict[str, dict[str, int | float]]


@dataclass(frozen=True)
class _HistoryEntry:
    device_name: str
    arrival_ms: int
    embedded_ms: int
    raw_values: bytes
    raw_entry: bytes
    values: dict[str, int | float | str]
    event_id: str
    entry_index: int
    single_entry_frame: bool


@dataclass(frozen=True)
class _ClockModel:
    slope: float
    intercept_ms: float
    anchors_ms: tuple[int, ...]
    candidate_anchor_count: int
    max_holdout_error_ms: int

    def normal_time_ms(self, embedded_ms: int) -> int:
        return round((embedded_ms - self.intercept_ms) / (1 + self.slope))


def plan_se01_replay(uplinks: Sequence[ArchiveUplink]) -> Se01ReplayPlan:
    """Plan only records in independently visible, clock-bracketed uplink gaps.

    The estimated time has a measured two-second error ceiling on retained anchor
    folds. A plan is evidence for a sink preflight, not permission to overwrite an
    existing sink row or to treat the estimated time as an exact device sample time.
    """

    normal: dict[str, list[ArchiveUplink]] = defaultdict(list)
    history: dict[str, list[_HistoryEntry]] = defaultdict(list)
    for uplink in uplinks:
        if uplink.device_name not in SE01_DEVICES:
            continue
        if uplink.f_port == 2:
            if len(uplink.payload) < 10:
                raise ValueError(f"Short SE01 FPort 2 payload in {uplink.event_id}")
            normal[uplink.device_name].append(uplink)
        elif uplink.f_port == 3:
            decoded = decode_se01_history(uplink.payload)
            records = iter(decoded)
            for entry_index in range(len(uplink.payload) // 11):
                raw = uplink.payload[entry_index * 11 : (entry_index + 1) * 11]
                if not any(raw):
                    continue
                record = next(records)
                history[uplink.device_name].append(
                    _HistoryEntry(
                        device_name=uplink.device_name,
                        arrival_ms=uplink.event_time_ms,
                        embedded_ms=record.timestamp_ms,
                        raw_values=raw[:6],
                        raw_entry=raw,
                        values=record.values,
                        event_id=uplink.event_id,
                        entry_index=entry_index,
                        single_entry_frame=len(uplink.payload) == 11,
                    )
                )

    held: Counter[str] = Counter()
    candidates: list[RecoveredObservation] = []
    models: dict[str, dict[str, int | float]] = {}
    for device_name in sorted(history):
        frames = sorted(normal[device_name], key=lambda item: item.event_time_ms)
        by_value: dict[bytes, list[ArchiveUplink]] = defaultdict(list)
        for frame in frames:
            by_value[frame.payload[4:10]].append(frame)
        model = _clock_model(history[device_name], by_value)
        if model is None:
            held["clock_model_unavailable"] += len(history[device_name])
            continue
        models[device_name] = {
            "candidate_anchors": model.candidate_anchor_count,
            "accepted_anchors": len(model.anchors_ms),
            "drift_seconds_per_day": round(model.slope * 86_400, 3),
            "max_holdout_error_ms": model.max_holdout_error_ms,
        }
        normal_times = [frame.event_time_ms for frame in frames]
        seen_history: set[tuple[int, bytes]] = set()
        raw_by_embedded: dict[int, set[bytes]] = defaultdict(set)
        for entry in history[device_name]:
            raw_by_embedded[entry.embedded_ms].add(entry.raw_values)
        for entry in sorted(
            history[device_name], key=lambda item: (item.embedded_ms, item.event_id)
        ):
            if len(raw_by_embedded[entry.embedded_ms]) > 1:
                held["conflicting_history_record"] += 1
                continue
            source_key = (entry.embedded_ms, entry.raw_values)
            if source_key in seen_history:
                held["repeated_history_record"] += 1
                continue
            seen_history.add(source_key)
            estimated_ms = model.normal_time_ms(entry.embedded_ms)
            position = bisect_left(model.anchors_ms, estimated_ms)
            if (
                position == 0
                or position == len(model.anchors_ms)
                or estimated_ms - model.anchors_ms[position - 1] > _ANCHOR_BRACKET_MS
                or model.anchors_ms[position] - estimated_ms > _ANCHOR_BRACKET_MS
            ):
                held["outside_clock_bracket"] += 1
                continue
            if estimated_ms > entry.arrival_ms:
                held["estimated_time_after_arrival"] += 1
                continue
            normal_position = bisect_left(normal_times, estimated_ms)
            if normal_position == 0 or normal_position == len(normal_times):
                held["outside_normal_coverage"] += 1
                continue
            before = frames[normal_position - 1]
            after = frames[normal_position]
            near_normal = [
                frame
                for frame in (before, after)
                if abs(frame.event_time_ms - estimated_ms) <= _NORMAL_CLEAR_MS
            ]
            if near_normal:
                reason = (
                    "matching_normal_uplink"
                    if any(frame.payload[4:10] == entry.raw_values for frame in near_normal)
                    else "conflicting_normal_uplink"
                )
                held[reason] += 1
                continue
            if not _cadence_gap(before.event_time_ms, estimated_ms, after.event_time_ms):
                held["no_five_minute_gap"] += 1
                continue
            candidates.append(
                RecoveredObservation(
                    device_name=device_name,
                    source_event_id=entry.event_id,
                    source_entry_index=entry.entry_index,
                    source_arrival_ms=entry.arrival_ms,
                    source_entry_sha256=sha256(entry.raw_entry).hexdigest(),
                    embedded_timestamp_ms=entry.embedded_ms,
                    estimated_timestamp_ms=estimated_ms,
                    values=entry.values,
                    clock_holdout_error_ms=model.max_holdout_error_ms,
                )
            )

    groups: list[list[RecoveredObservation]] = []
    for item in sorted(
        candidates, key=lambda current: (current.device_name, current.estimated_timestamp_ms)
    ):
        if (
            groups
            and groups[-1][0].device_name == item.device_name
            and item.estimated_timestamp_ms - groups[-1][0].estimated_timestamp_ms
            <= _NORMAL_CLEAR_MS
        ):
            groups[-1].append(item)
        else:
            groups.append([item])
    safe: list[RecoveredObservation] = []
    for group in groups:
        if len(group) == 1:
            safe.extend(group)
        else:
            held["multiple_history_records_in_gap"] += len(group)
    return Se01ReplayPlan(
        candidates=tuple(
            sorted(safe, key=lambda item: (item.device_name, item.estimated_timestamp_ms))
        ),
        held_by_reason=dict(sorted(held.items())),
        clock_models=models,
    )


def _cadence_gap(before_ms: int, target_ms: int, after_ms: int) -> bool:
    if after_ms - before_ms > _MAX_GAP_MS:
        return False
    for distance in (target_ms - before_ms, after_ms - target_ms):
        periods = round(distance / _CADENCE_MS)
        if periods < 1 or abs(distance - periods * _CADENCE_MS) > _CADENCE_TOLERANCE_MS:
            return False
    return True


def _clock_model(
    entries: Sequence[_HistoryEntry],
    by_value: dict[bytes, list[ArchiveUplink]],
) -> _ClockModel | None:
    pairs: list[tuple[int, int]] = []
    for entry in entries:
        if not entry.single_entry_frame:
            continue
        matching = [
            frame
            for frame in by_value.get(entry.raw_values, ())
            if 0 <= entry.arrival_ms - frame.event_time_ms <= _NORMAL_MATCH_MS
        ]
        if len(matching) == 1:
            frame = matching[0]
            pairs.append((frame.event_time_ms, entry.embedded_ms - frame.event_time_ms))
    pairs.sort()
    if len(pairs) < 12 or pairs[-1][0] - pairs[0][0] < 7 * 86_400_000:
        return None
    initial = _fit_clock(pairs)
    if initial is None:
        return None
    slope, intercept = initial
    accepted = [
        pair
        for pair in pairs
        if abs(pair[1] - (slope * pair[0] + intercept)) <= _MAX_ANCHOR_RESIDUAL_MS
    ]
    if len(accepted) < 12 or len(accepted) * 10 < len(pairs) * 9:
        return None
    refit = _fit_clock(accepted)
    if refit is None:
        return None
    slope, intercept = refit
    errors: list[int] = []
    for fold in range(5):
        training = [pair for index, pair in enumerate(accepted) if index % 5 != fold]
        validation = [pair for index, pair in enumerate(accepted) if index % 5 == fold]
        trained = _fit_clock(training)
        if trained is None:
            return None
        fold_slope, fold_intercept = trained
        errors.extend(
            round(abs(offset - (fold_slope * time_ms + fold_intercept)))
            for time_ms, offset in validation
        )
    maximum = max(errors)
    if maximum > _MAX_HOLDOUT_ERROR_MS:
        return None
    return _ClockModel(
        slope=slope,
        intercept_ms=intercept,
        anchors_ms=tuple(pair[0] for pair in accepted),
        candidate_anchor_count=len(pairs),
        max_holdout_error_ms=maximum,
    )


def _fit_clock(pairs: Sequence[tuple[int, int]]) -> tuple[float, float] | None:
    slopes = [
        (later_offset - offset) / (later_ms - time_ms)
        for index, (time_ms, offset) in enumerate(pairs)
        for later_ms, later_offset in pairs[index + 1 :]
        if later_ms - time_ms >= 86_400_000
    ]
    if not slopes:
        return None
    slope = median(slopes)
    intercept = median(offset - slope * time_ms for time_ms, offset in pairs)
    return slope, intercept


__all__ = ["ArchiveUplink", "RecoveredObservation", "Se01ReplayPlan", "plan_se01_replay"]
