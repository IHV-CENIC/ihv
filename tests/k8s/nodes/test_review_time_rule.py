"""Exercise the node review time rule and its Prometheus read."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from k8s.nodes.review_time_rule import (
    NodeState,
    describe,
    earliest_pass,
    hostname_pattern,
    node_state,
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


def test_the_state_read_gives_presence_ready_conditions_taints_and_cordon():
    """Read five instant series and fill a state for each node, also one that NRP dropped."""

    queries: list[str] = []
    answers = {
        "kube_node_info": [{"metric": {"node": "a.example"}}],
        'condition="Ready"': [{"metric": {"node": "a.example", "status": "false"}}],
        'condition!="Ready"': [
            {"metric": {"node": "a.example", "condition": "DiskPressure"}},
        ],
        "kube_node_spec_taint": [
            {
                "metric": {
                    "node": "a.example",
                    "key": "node.kubernetes.io/unreachable",
                    "effect": "NoExecute",
                }
            }
        ],
        "kube_node_spec_unschedulable": [{"metric": {"node": "a.example"}, "value": [0, "1"]}],
    }

    def fetch(url: str, endpoint: str, params: dict[str, str], timeout: int) -> dict[str, Any]:
        """Answer each instant query by the metric or condition that it names."""

        assert endpoint == "query"
        queries.append(params["query"])
        for marker, result in answers.items():
            if marker in params["query"]:
                return {"data": {"result": result}}
        raise AssertionError(params["query"])

    states = node_state(["a.example", "b.example"], fetch=fetch)
    assert len(queries) == 5
    assert all('node=~"a\\\\.example|b\\\\.example"' in query for query in queries)
    assert states["a.example"] == NodeState(
        present=True,
        ready="false",
        conditions=["DiskPressure"],
        taints=["node.kubernetes.io/unreachable:NoExecute"],
        unschedulable=True,
    )
    assert states["b.example"] == NodeState(
        present=False, ready=None, conditions=[], taints=[], unschedulable=None
    )
    assert describe(states["a.example"]) == (
        "Ready=false; DiskPressure; cordoned; taint `node.kubernetes.io/unreachable:NoExecute`"
    )
    assert describe(states["b.example"]) == "not listed"


def test_the_table_adds_a_state_column_only_when_the_state_was_read():
    """Show each node state in its own column, and keep the old table without a read."""

    registry = {"nodes": {"a.example": {"review_due": "2026-12-25", "classes": ["unstable"]}}}
    ready = NodeState(
        present=True, ready="true", conditions=[], taints=[], unschedulable=False
    )
    due = date(2026, 12, 25)
    plain = table(review(registry, due, {}, T0))
    assert "State" not in plain
    rows = review(registry, due, {}, T0, {"a.example": ready})
    assert rows[0].state == ready
    assert table(rows).splitlines()[-1] == (
        "| `a.example` | unstable | 0 | none | passes | Ready |"
    )


def test_the_state_read_repeats_an_empty_answer_for_a_metric_of_every_node():
    """Read again when a replica returns no series, and count a Ready series as presence."""

    calls: dict[str, int] = {}

    def fetch(url: str, endpoint: str, params: dict[str, str], timeout: int) -> dict[str, Any]:
        """Answer the first read of each metric with no series, as one replica did."""

        query = params["query"]
        metric = next(
            name
            for name in (
                "kube_node_info",
                'condition="Ready"',
                'condition!="Ready"',
                "kube_node_spec_taint",
                "kube_node_spec_unschedulable",
            )
            if name in query
        )
        calls[metric] = calls.get(metric, 0) + 1
        if calls[metric] == 1:
            return {"data": {"result": []}}
        result = {
            "kube_node_info": [{"metric": {"node": "a.example"}}],
            'condition="Ready"': [
                {"metric": {"node": "a.example", "status": "true"}},
                {"metric": {"node": "b.example", "status": "unknown"}},
            ],
            "kube_node_spec_unschedulable": [
                {"metric": {"node": "a.example"}, "value": [0, "0"]}
            ],
        }.get(metric, [])
        return {"data": {"result": result}}

    states = node_state(["a.example", "b.example"], fetch=fetch)
    assert calls == {
        "kube_node_info": 2,
        'condition="Ready"': 2,
        'condition!="Ready"': 1,
        "kube_node_spec_taint": 1,
        "kube_node_spec_unschedulable": 2,
    }
    assert states["a.example"].present and states["a.example"].unschedulable is False
    assert states["b.example"].present and states["b.example"].ready == "unknown"
