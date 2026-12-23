"""Apply the node review time rule to the registry records due on one day.

An Unstable record can go when its node had at most 10 not-Ready minutes in seven days and none
in the last 72 hours. The public Prometheus gives each not-Ready minute from a range read at
1-minute steps. For each record due on the given day, the report gives the minute count, the
last minute, and the earliest time that the record can pass if no new fault comes. A 1-minute
read can miss a fault shorter than one minute.

Example:
    python -m k8s.nodes.review_time_rule --due 2026-12-25 --out tmp/tasks/dev/<task>/rule.json
"""

from __future__ import annotations

import argparse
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
class Row:
    """The time rule result of one registry record."""

    node: str
    classes: list[str]
    minutes: int
    last: str | None
    earliest_pass: str | None
    passes: bool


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


def review(
    registry: dict[str, Any], due: date, minutes: dict[str, list[datetime]], now: datetime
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
            )
        )
    return rows


def table(rows: Sequence[Row]) -> str:
    """Return the rows as a Markdown table in UTC minutes."""

    def minute(text: str | None) -> str:
        """Return one ISO time as a month, day, and UTC minute."""

        return datetime.fromisoformat(text).strftime("%B %-d, %H:%M") if text else "none"

    lines = [
        "| Node | Class | Minutes | Last not Ready (UTC) | Earliest pass (UTC) |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for row in rows:
        earliest = "passes" if row.passes else minute(row.earliest_pass)
        lines.append(
            f"| `{row.node}` | {', '.join(row.classes)} | {row.minutes} | {minute(row.last)} "
            f"| {earliest} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Print the time rule table of the records due on one day, and save its JSON."""

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--due", type=date.fromisoformat, required=True)
    parser.add_argument("--registry", type=Path, default=MANIFEST)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", type=Path, help="JSON file for the rows and their minutes")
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
    rows = review(registry, args.due, minutes, now)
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
