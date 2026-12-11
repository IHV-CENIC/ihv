"""Check bounded SE01 clock recovery and fail-closed admission."""

from __future__ import annotations

from sensors.chirpstack.dragino_se01_replay_plan import (
    ArchiveUplink,
    plan_se01_replay,
)


_START_MS = 1_780_000_000_000
_SIX_HOURS_MS = 6 * 60 * 60 * 1_000
_FIVE_MINUTES_MS = 5 * 60 * 1_000


def _raw_values(number: int) -> bytes:
    return (1_000 + number).to_bytes(2, "big") + b"\x09\xc4\x00\x25"


def _normal(time_ms: int, raw: bytes, identifier: str) -> ArchiveUplink:
    return ArchiveUplink(
        "SE01-LS-1", 2, time_ms, b"\x0f\x78\x0c\xcc" + raw + b"\x10", identifier
    )


def _history(
    time_ms: int,
    raw: bytes,
    embedded_ms: int,
    identifier: str,
    *,
    zero_prefix: bool = False,
) -> ArchiveUplink:
    entry = raw + b"\x80" + (embedded_ms // 1_000).to_bytes(4, "big")
    payload = b"\x00" * 11 + entry if zero_prefix else entry
    return ArchiveUplink("SE01-LS-1", 3, time_ms, payload, identifier)


def _clock_offset_ms(time_ms: int) -> int:
    days = (time_ms - _START_MS) / (24 * 60 * 60 * 1_000)
    return round((30 + days * 20) * 1_000)


def _archive(*, conflicting_normal: bool = False) -> tuple[list[ArchiveUplink], int]:
    frames: list[ArchiveUplink] = []
    for number in range(41):
        time_ms = _START_MS + number * _SIX_HOURS_MS
        raw = _raw_values(number)
        frames.append(_normal(time_ms, raw, f"normal-{number}"))
        embedded = time_ms + _clock_offset_ms(time_ms)
        if number == 15:
            embedded += _FIVE_MINUTES_MS  # A repeated-value false anchor.
        frames.append(_history(time_ms + 1_100, raw, embedded, f"anchor-{number}"))
    before_ms = _START_MS + 20 * _SIX_HOURS_MS
    missing_ms = before_ms + _FIVE_MINUTES_MS
    frames.append(_normal(missing_ms + _FIVE_MINUTES_MS, _raw_values(90), "normal-after-gap"))
    if conflicting_normal:
        frames.append(_normal(missing_ms, _raw_values(91), "conflicting-normal"))
    frames.append(
        _history(
            missing_ms + 10 * _FIVE_MINUTES_MS,
            _raw_values(92),
            missing_ms + _clock_offset_ms(missing_ms),
            "missing-history",
            zero_prefix=True,
        )
    )
    return frames, missing_ms


def test_plans_bracketed_gap_and_rejects_false_anchor() -> None:
    """Recover a bracketed gap within two seconds and reject the false clock anchor."""
    frames, missing_ms = _archive()

    plan = plan_se01_replay(frames)

    assert len(plan.candidates) == 1
    candidate = plan.candidates[0]
    assert candidate.source_event_id == "missing-history"
    assert candidate.source_entry_index == 1
    assert abs(candidate.estimated_timestamp_ms - missing_ms) < 2_000
    assert candidate.clock_holdout_error_ms <= 2_000
    assert plan.clock_models["SE01-LS-1"]["candidate_anchors"] == 41
    assert plan.clock_models["SE01-LS-1"]["accepted_anchors"] == 40


def test_holds_gap_when_a_conflicting_normal_uplink_exists() -> None:
    """Hold a history entry when a conflicting normal uplink exists at its time."""
    frames, _ = _archive(conflicting_normal=True)

    plan = plan_se01_replay(frames)

    assert not plan.candidates
    assert plan.held_by_reason["conflicting_normal_uplink"] >= 1


def test_repeated_history_frame_does_not_create_a_second_candidate() -> None:
    """Make one candidate from a repeated history frame and hold the repeat."""
    frames, _ = _archive()
    duplicate = next(frame for frame in frames if frame.event_id == "missing-history")
    frames.append(duplicate)

    plan = plan_se01_replay(frames)

    assert len(plan.candidates) == 1
    assert plan.held_by_reason["repeated_history_record"] == 1


def test_no_clock_model_keeps_history_held() -> None:
    """Hold every history entry when too few anchors exist to build a clock model."""
    frames, _ = _archive()
    plan = plan_se01_replay(frames[:6])

    assert not plan.candidates
    assert plan.held_by_reason["clock_model_unavailable"] == 3
