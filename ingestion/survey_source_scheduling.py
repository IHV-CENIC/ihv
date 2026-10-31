"""Bound source-review turns while unfinished stages and ordinary sources share progress."""

from dataclasses import dataclass
from datetime import date
import re
from typing import Any

_CAPTURE = re.compile(r"DJI_(\d{4})(\d{2})(\d{2})\d{4}_\d{3,6}")


@dataclass(frozen=True)
class SourceReviewTurn:
    """One physical source, its native-review budget and optional ordinary cursor advance."""

    prefix: str
    next_source_cursor: int | None
    budget_seconds: float


def _capture_day(prefix: str) -> date | None:
    """Use a valid capture date only to select a review turn, never to qualify a source."""
    match = _CAPTURE.fullmatch(prefix.rstrip("/").split("/")[-1])
    if not match:
        return None
    try:
        return date(*(int(value) for value in match.groups()))
    except ValueError:
        return None


def source_review_turns(state: dict[str, Any], *, now: float) -> list[SourceReviewTurn]:
    """Rotate one priority stage before ordinary turns within the existing source cap."""
    records = state["sources"]
    prefixes = sorted(records)
    if not prefixes:
        return []
    qualified_days = {
        _capture_day(prefix)
        for prefix in prefixes
        if records[prefix].get("status") == "qualified" and records[prefix].get("report")
    } - {None}
    layouts = []
    companions = []
    for prefix in prefixes:
        item = records[prefix]
        if now < item.get("retry_after", 0):
            continue
        if item.get("status") == "pending_layout":
            layouts.append(prefix)
        elif (
            item.get("status") == "pending"
            and item.get("report")
            and now - item.get("stable_since", now) >= 7200
            and _capture_day(prefix) in qualified_days
        ):
            companions.append(prefix)
    lanes = (("layout_cursor", layouts), ("companion_cursor", companions))
    lane = int(state.get("source_priority_lane", 0)) % len(lanes)
    priority = None
    for offset in range(len(lanes)):
        selected = (lane + offset) % len(lanes)
        key, candidates = lanes[selected]
        if candidates:
            cursor = int(state.get(key, 0)) % len(candidates)
            priority = candidates[cursor]
            state[key] = (cursor + 1) % len(candidates)
            state["source_priority_lane"] = (selected + 1) % len(lanes)
            break
    start = int(state.get("source_cursor", 0)) % len(prefixes)
    turns = [SourceReviewTurn(priority, None, 30)] if priority else []
    for offset in range(min(16, len(prefixes))):
        index = (start + offset) % len(prefixes)
        if prefixes[index] != priority:
            turns.append(SourceReviewTurn(prefixes[index], (index + 1) % len(prefixes), 120))
    return turns[:16]
