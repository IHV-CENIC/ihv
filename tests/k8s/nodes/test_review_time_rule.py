"""Exercise the node review time rule and its Prometheus read."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from k8s.nodes.review_time_rule import (
    earliest_pass,
    hostname_pattern,
    not_ready_minutes,
    review,
    table,
)

T0 = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


def _minutes(*offsets_hours: float) -> list[datetime]:
    """Return the minutes at these hours after T0."""

    return [T0 + timedelta(hours=hours) for hours in offsets_hours]


def test_a_node_with_no_not_ready_minute_has_no_wait():
    """Return no pass time when the node was Ready in every minute."""

    assert earliest_pass([]) is None


def test_a_few_minutes_pass_72_hours_after_the_last_one():
    """Let a node with at most 10 minutes pass 72 hours after its last minute."""

    minutes = _minutes(0, 30, 50)
    assert earliest_pass(minutes) == minutes[-1] + timedelta(hours=72)


def test_too_many_minutes_pass_when_enough_leave_the_window():
    """Wait until the count in seven days is 10, when that is later than the quiet period."""

    early = _minutes(*[0.01 * i for i in range(5)])
    late = _minutes(*[48 + 0.01 * i for i in range(7)])
    # 12 minutes: the second oldest must leave the window, seven days after it came.
    assert earliest_pass(late + early) == early[1] + timedelta(days=7)


def test_the_quiet_period_wins_when_it_ends_later():
    """Use the 72-hour quiet period when the count falls to 10 before it ends."""

    minutes = _minutes(*[0.01 * i for i in range(11)], 150)
    assert earliest_pass(minutes) == minutes[-1] + timedelta(hours=72)


def test_the_hostname_pattern_escapes_each_dot_for_a_promql_string():
    """Write two backslashes before each dot, which PromQL reads as one regex escape."""

    assert hostname_pattern(["a.b", "c"]) == "a\\\\.b|c"


def test_the_read_lists_each_minute_of_each_node():
    """Read seven days at 1-minute steps, and keep an empty list for a node with no series."""

    calls: list[tuple[str, dict[str, str]]] = []
    stamp = T0.timestamp()

    def fetch(url: str, endpoint: str, params: dict[str, str], timeout: int) -> dict[str, Any]:
        """Record the request and return one series for the first node."""

        calls.append((endpoint, params))
        return {
            "data": {
                "result": [
                    {
                        "metric": {"node": "a.example"},
                        "values": [[stamp, "0"], [stamp + 60, "0"]],
                    }
                ]
            }
        }

    end = T0 + timedelta(days=1, seconds=42)
    found = not_ready_minutes(["a.example", "b.example"], end, fetch=fetch)
    assert found == {"a.example": [T0, T0 + timedelta(minutes=1)], "b.example": []}
    endpoint, params = calls[0]
    assert endpoint == "query_range"
    assert params["step"] == "60"
    assert int(params["end"]) - int(params["start"]) == 7 * 86400
    assert int(params["end"]) % 60 == 0
    assert 'node=~"a\\\\.example|b\\\\.example"' in params["query"]


def test_the_review_lists_only_the_records_due_that_day():
    """Report each due record with its count, last minute, and whether it passes now."""

    registry = {
        "nodes": {
            "b.example": {"review_due": "2026-12-25", "classes": ["unstable"]},
            "a.example": {"review_due": "2026-12-25", "classes": ["workload"]},
            "c.example": {"review_due": "2026-12-26", "classes": ["unstable"]},
        }
    }
    minutes = {"b.example": _minutes(0, 1)}
    now = T0 + timedelta(hours=72)
    rows = review(registry, date(2026, 12, 25), minutes, now)
    assert [row.node for row in rows] == ["a.example", "b.example"]
    assert rows[0].minutes == 0 and rows[0].passes and rows[0].earliest_pass is None
    assert rows[1].minutes == 2 and not rows[1].passes
    assert rows[1].earliest_pass == (T0 + timedelta(hours=73)).isoformat()
    rendered = table(rows)
    assert "| `a.example` | workload | 0 | none | passes |" in rendered
    assert "December 19, 11:00" in rendered
