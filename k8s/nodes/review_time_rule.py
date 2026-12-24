"""Apply the node review time rule to the registry records due on one day.

An Unstable record can go when its node had at most 10 not-Ready minutes in seven days and none
in the last 72 hours. The public Prometheus gives each not-Ready minute from a range read at
1-minute steps. For each record due on the given day, the report gives the minute count, the
last minute, and the earliest time that the record can pass if no new fault comes. A 1-minute
read can miss a fault shorter than one minute. With ``--state`` it also reads the current state
of each node: whether NRP still lists it, its Ready status, other true conditions, taints, and
whether it is cordoned.

Example:
    python -m k8s.nodes.review_time_rule --due 2026-12-25 --state \
        --out tmp/tasks/dev/<task>/rule.json
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

from k8s.diagnostics.prometheus_query import DEFAULT_URL, request
from k8s.nodes.cluster_node_exclusions import MANIFEST, read_json

LIMIT = 10
QUIET = timedelta(hours=72)
WINDOW = timedelta(days=7)
STEP = 60

Request = Callable[[str, str, dict[str, str], int], dict[str, Any]]


@dataclass(frozen=True)
class NodeState:
    """The current Prometheus state of one node.

    ``ready`` is the status of the Ready condition: ``true``, ``false``, or ``unknown``, or
    None when the node has no Ready series. ``conditions`` lists the other conditions that are
    true, such as ``DiskPressure``. Each taint reads ``key:effect``.
    """

    present: bool
    ready: str | None
    conditions: list[str]
    taints: list[str]
    unschedulable: bool | None


@dataclass(frozen=True)
class Row:
    """The time rule result of one registry record, with the node state when it was read."""

    node: str
    classes: list[str]
    minutes: int
    last: str | None
    earliest_pass: str | None
    passes: bool
    state: NodeState | None = None


def earliest_pass(
    minutes: Sequence[datetime], *, limit: int = LIMIT, quiet: timedelta = QUIET
) -> datetime | None:
    """Return the first time that the minutes meet the rule, or None when there are none.

    The rule needs the last minute at least ``quiet`` before the time, and at most ``limit``
    minutes in the seven days before it. A minute leaves the window seven days after it came.
    """

    ordered = sorted(minutes)
    if not ordered:
        return None
    candidates = [ordered[-1] + quiet]
    if len(ordered) > limit:
        candidates.append(ordered[len(ordered) - limit - 1] + WINDOW)
    return max(candidates)


def hostname_pattern(nodes: Sequence[str]) -> str:
    """Return a PromQL regular expression that matches exactly these hostnames.

    PromQL reads a backslash escape in a double-quoted string, so each dot needs two.
    """

    return "|".join(node.replace(".", "\\\\.") for node in nodes)


def not_ready_minutes(
    nodes: Sequence[str],
    end: datetime,
    *,
    url: str = DEFAULT_URL,
    timeout: int = 90,
    fetch: Request = request,
) -> dict[str, list[datetime]]:
    """Return each minute of the seven days before ``end`` when a node was not Ready."""

    stop = int(end.timestamp()) // STEP * STEP
    expression = (
        f'max by (node) (kube_node_status_condition{{node=~"{hostname_pattern(nodes)}",'
        'condition="Ready",status="true"}) == 0'
    )
    window = {
        "query": expression,
        "start": str(stop - int(WINDOW.total_seconds())),
        "end": str(stop),
        "step": str(STEP),
    }
    payload = fetch(url, "query_range", window, timeout)
    found: dict[str, list[datetime]] = {node: [] for node in nodes}
    for series in payload["data"]["result"]:
        node = series["metric"]["node"]
        found.setdefault(node, []).extend(
            datetime.fromtimestamp(float(stamp), UTC) for stamp, _ in series["values"]
        )
    return found


def node_state(
    nodes: Sequence[str],
    *,
    url: str = DEFAULT_URL,
    timeout: int = 90,
    fetch: Request = request,
    attempts: int = 3,
) -> dict[str, NodeState]:
    """Return the current state of each node from five instant reads.

    A node with neither a ``kube_node_info`` nor a Ready series has left the cluster, or NRP
    renamed it. The public endpoint spreads reads over Prometheus replicas, and on December 23
    one replica answered a read of ``kube_node_info`` with no series while the others had all
    11 nodes. So a read of a metric that every listed node has is repeated, up to ``attempts``
    times in all, while it returns no series.
    """

    selector = f'node=~"{hostname_pattern(nodes)}"'

    def read(expression: str, *, every_node: bool = False) -> list[dict[str, Any]]:
        """Return the series of one query, and repeat an empty read of a per-node metric."""

        for _ in range(attempts if every_node else 1):
            result = fetch(url, "query", {"query": expression}, timeout)["data"]["result"]
            if result:
                break
        return result

    ready = {
        series["metric"]["node"]: series["metric"]["status"]
        for series in read(
            f"max by (node, status) (kube_node_status_condition{{{selector},"
            'condition="Ready"}) == 1',
            every_node=True,
        )
    }
    present = set(ready) | {
        series["metric"]["node"]
        for series in read(f"kube_node_info{{{selector}}}", every_node=True)
    }
    conditions: dict[str, set[str]] = defaultdict(set)
    for series in read(
        f"max by (node, condition) (kube_node_status_condition{{{selector},"
        'condition!="Ready",status="true"}) == 1'
    ):
        conditions[series["metric"]["node"]].add(series["metric"]["condition"])
    taints: dict[str, set[str]] = defaultdict(set)
    for series in read(f"kube_node_spec_taint{{{selector}}}"):
        metric = series["metric"]
        taints[metric["node"]].add(f"{metric.get('key', '')}:{metric.get('effect', '')}")
    cordoned = {
        series["metric"]["node"]: series["value"][1] == "1"
        for series in read(
            f"max by (node) (kube_node_spec_unschedulable{{{selector}}})", every_node=True
        )
    }
    return {
        node: NodeState(
            present=node in present,
            ready=ready.get(node),
            conditions=sorted(conditions[node]),
            taints=sorted(taints[node]),
            unschedulable=cordoned.get(node),
        )
        for node in nodes
    }


def describe(state: NodeState) -> str:
    """Return the node state as short text for one table cell."""

    if not state.present:
        return "not listed"
    parts = ["Ready" if state.ready == "true" else f"Ready={state.ready or 'none'}"]
    parts += state.conditions
    if state.unschedulable:
        parts.append("cordoned")
    parts += [f"taint `{taint}`" for taint in state.taints]
    return "; ".join(parts)


def review(
    registry: dict[str, Any],
    due: date,
    minutes: dict[str, list[datetime]],
    now: datetime,
    states: dict[str, NodeState] | None = None,
) -> list[Row]:
    """Return the time rule result of each record due on ``due``, in hostname order."""

    rows = []
    for node in sorted(registry["nodes"]):
        record = registry["nodes"][node]
        if date.fromisoformat(record["review_due"]) != due:
            continue
        found = sorted(minutes.get(node, []))
        first = earliest_pass(found)
        rows.append(
            Row(
                node=node,
                classes=list(record["classes"]),
                minutes=len(found),
                last=found[-1].isoformat() if found else None,
                earliest_pass=first.isoformat() if first else None,
                passes=first is None or first <= now,
                state=(states or {}).get(node),
            )
        )
    return rows


def table(rows: Sequence[Row]) -> str:
    """Return the rows as a Markdown table in UTC minutes."""

    def minute(text: str | None) -> str:
        """Return one ISO time as a month, day, and UTC minute."""

        return datetime.fromisoformat(text).strftime("%B %-d, %H:%M") if text else "none"

    with_state = any(row.state for row in rows)
    lines = [
        "| Node | Class | Minutes | Last not Ready (UTC) | Earliest pass (UTC) |"
        + (" State |" if with_state else ""),
        "| --- | --- | ---: | --- | --- |" + (" --- |" if with_state else ""),
    ]
    for row in rows:
        earliest = "passes" if row.passes else minute(row.earliest_pass)
        line = (
            f"| `{row.node}` | {', '.join(row.classes)} | {row.minutes} | {minute(row.last)} "
            f"| {earliest} |"
        )
        if with_state:
            line += f" {describe(row.state) if row.state else 'not read'} |"
        lines.append(line)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Print the time rule table of the records due on one day, and save its JSON."""

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--due", type=date.fromisoformat, required=True)
    parser.add_argument("--registry", type=Path, default=MANIFEST)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", type=Path, help="JSON file for the rows and their minutes")
    parser.add_argument(
        "--state", action="store_true", help="also read the current state of each node"
    )
    args = parser.parse_args(argv)
    registry = read_json(args.registry)
    nodes = sorted(
        node
        for node, record in registry["nodes"].items()
        if date.fromisoformat(record["review_due"]) == args.due
    )
    if not nodes:
        print(f"No record is due on {args.due}.")
        return 0
    now = datetime.now(UTC)
    minutes = not_ready_minutes(nodes, now, url=args.url)
    states = node_state(nodes, url=args.url) if args.state else None
    rows = review(registry, args.due, minutes, now, states)
    print(table(rows))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(
                {
                    "read_at": now.isoformat(timespec="seconds"),
                    "due": args.due.isoformat(),
                    "rows": [asdict(row) for row in rows],
                    "minutes": {
                        node: [m.isoformat() for m in sorted(found)]
                        for node, found in minutes.items()
                    },
                },
                indent=2,
            )
            + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
