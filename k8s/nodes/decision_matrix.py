"""Give node exclusion records from classified harms by fixed rules, not a case-by-case ask.

A triage of a failed run writes ``harms.json`` beside its record, one entry for each failed
run of our Pods that it traced to a node:

```json
{"harms": [{"host": "cph-dgx-node2.humboldt.edu", "at": "2027-01-01T03:08:00Z",
            "kind": "network", "workload": "ihv-chirpstack-archive-deadman",
            "evidence": "tmp/tasks/dev/failures-0101-0322/README.md"}]}
```

Kinds of harm:

- ``runtime``: the container runtime or the kubelet failed to start or stop a container, or
  did not see its exit.
- ``network``: a Pod failed DNS, TCP, or TLS to a cluster or NRP service, and the same
  workload passed on other nodes.
- ``not_ready``: the node went not Ready while our Pod ran.
- ``unreachable``: a probe on the node failed again to reach the registry, S3, or DNS.
- ``issue``: NRP tainted the node ``nautilus.io/issue``, cordoned it outside planned work, or
  removed it.
- ``gpu``: the GPU or its driver failed, or the node lists no allocatable GPU.
- ``workload``: one workload failed while others passed on the node. It names ``profiles``.

``planned: true`` marks a harm inside a planned reboot or an NRP cordon window, or in the 15
minutes after it. The December 30 rule excludes those harms. On one node, skip a harm
less than 10 minutes after the last counted harm of the same kind. A node harm counts as a
cluster event when node harms at 3 or more sites fall within 15 minutes of it.

``ROWS`` gives the class and the days to the review of each row. A host takes every row that
matches it. ``unusable`` covers ``unstable``, and the record takes the earliest review. A host
that already has each class keeps its record as it is. A host with a record gets the missing
classes and the earlier of the two review dates.

``review`` decides the due records of the class ``unstable`` alone: release when the node
passes the time rule and has no counted harm since its last review, else keep with twice the
last period, at most 30 days. A record with another class keeps its probe review.

Example:
    python -m k8s.nodes.decision_matrix add --now 2027-01-02T03:00:00Z \\
        --evidence tmp/tasks/dev/node-matrix-0102/README.md \\
        --out tmp/tasks/dev/node-matrix-0102/decisions.json
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, read_json

WINDOW = timedelta(days=7)
SAME_EVENT = timedelta(minutes=10)
CLUSTER_EVENT = timedelta(minutes=15)
CLUSTER_SITES = 3
MAX_PERIOD = 30
NODE_KINDS = {"runtime", "network", "not_ready"}
KINDS = NODE_KINDS | {"unreachable", "issue", "gpu", "workload"}


@dataclass(frozen=True)
class Row:
    """One row of the matrix: what it needs, the class it gives, and the days to review."""

    name: str
    text: str
    kind: str
    minimum: int
    maximum: int | None
    klass: str
    days: int


ROWS = (
    Row("issue", "NRP marked the node with an issue", "issue", 1, None, "unusable", 7),
    Row(
        "unreachable", "a probe confirmed a path fault", "unreachable", 1, None, "unusable", 14
    ),
    Row("gpu", "the GPU failed", "gpu", 1, None, "gpu", 30),
    Row("repeated", "2 or more node harms in 7 days", "node", 2, None, "unstable", 7),
    Row("single", "1 node harm in 7 days, an ambiguous cause", "node", 1, 1, "unstable", 3),
    Row(
        "workload", "one workload failed twice in 7 days", "workload", 2, None, "workload", 14
    ),
)


@dataclass(frozen=True)
class Harm:
    """One classified failed run of our Pods on a node."""

    host: str
    at: datetime
    kind: str
    workload: str
    evidence: str
    planned: bool = False
    profiles: tuple[str, ...] = ()

    @classmethod
    def parse(cls, entry: Mapping[str, Any]) -> Harm:
        """Return a harm from one ``harms.json`` entry, or raise ValueError."""

        kind = entry["kind"]
        if kind not in KINDS:
            raise ValueError(f"Unknown harm kind {kind!r} for {entry['host']}")
        profiles = tuple(entry.get("profiles", ()))
        if (kind == "workload") != bool(profiles):
            raise ValueError(f"Only a workload harm names profiles: {entry['host']} {kind}")
        at = datetime.fromisoformat(entry["at"])
        if at.tzinfo is None:
            raise ValueError(f"A harm time needs a zone: {entry['at']}")
        at = at.astimezone(UTC)
        return cls(
            entry["host"],
            at,
            kind,
            entry["workload"],
            entry["evidence"],
            bool(entry.get("planned", False)),
            profiles,
        )


@dataclass
class Outcome:
    """What the matrix gives one host, and the harms it counted and left out."""

    host: str
    rows: list[Row] = field(default_factory=list)
    counted: list[Harm] = field(default_factory=list)
    left_out: list[tuple[Harm, str]] = field(default_factory=list)


def site_of(host: str, sites: Mapping[str, str]) -> str:
    """Return the site of a host: its zone label, or else its domain."""

    return sites.get(host) or host.partition(".")[2] or host


def _site_counts(harms: Sequence[Harm], sites: Mapping[str, str]) -> dict[datetime, int]:
    """Count distinct sites in each inclusive window of unplanned node failures."""
    events = sorted(
        (h.at, site_of(h.host, sites)) for h in harms if h.kind in NODE_KINDS and not h.planned
    )
    counts = {}
    active: Counter[str] = Counter()
    left = right = 0
    for at, _ in events:
        while right < len(events) and events[right][0] - at <= CLUSTER_EVENT:
            active[events[right][1]] += 1
            right += 1
        while at - events[left][0] > CLUSTER_EVENT:
            site = events[left][1]
            active[site] -= 1
            if not active[site]:
                del active[site]
            left += 1
        counts[at] = len(active)
    return counts


def _count(
    harms: Sequence[Harm], sites: Mapping[str, str], now: datetime
) -> dict[str, Outcome]:
    """Sort the harms of the window into counted and left out, by host."""

    recent = [harm for harm in harms if now - WINDOW <= harm.at <= now]
    near = _site_counts(recent, sites)
    outcomes: dict[str, Outcome] = {}
    for harm in sorted(recent, key=lambda harm: (harm.host, harm.at)):
        outcome = outcomes.setdefault(harm.host, Outcome(harm.host))
        if harm.planned:
            outcome.left_out.append((harm, "inside planned work"))
            continue
        if harm.kind in NODE_KINDS and near[harm.at] >= CLUSTER_SITES:
            outcome.left_out.append((harm, f"cluster event at {near[harm.at]} sites"))
            continue
        last = next((h for h in reversed(outcome.counted) if h.kind == harm.kind), None)
        if last and harm.at - last.at < SAME_EVENT:
            outcome.left_out.append((harm, f"same event as {last.at:%H:%M}"))
            continue
        outcome.counted.append(harm)
    return outcomes


def _match(outcome: Outcome) -> list[Row]:
    """Return the rows that the counted harms of one host match."""

    rows = []
    node = sum(harm.kind in NODE_KINDS for harm in outcome.counted)
    workloads: dict[str, int] = {}
    for harm in outcome.counted:
        if harm.kind == "workload":
            workloads[harm.workload] = workloads.get(harm.workload, 0) + 1
    for row in ROWS:
        if row.kind == "node":
            found = node
        elif row.kind == "workload":
            found = max(workloads.values(), default=0)
        else:
            found = sum(harm.kind == row.kind for harm in outcome.counted)
        if found >= row.minimum and (row.maximum is None or found <= row.maximum):
            rows.append(row)
    if any(row.klass == "unusable" for row in rows):
        rows = [row for row in rows if row.klass != "unstable"]
    return rows


def _reason(outcome: Outcome) -> str:
    """Return the record reason: each row and each counted harm, in full."""

    rows = "; ".join(f"{row.text}, class {row.klass}" for row in outcome.rows)
    harms = "; ".join(
        f"{harm.kind} at {harm.at:%H:%M} UTC on {harm.at:%B} {harm.at.day} ({harm.workload})"
        for harm in outcome.counted
    )
    return f"Decision matrix: {rows}. Counted harms outside planned work: {harms}."


def add(
    registry: Mapping[str, Any],
    harms: Sequence[Harm],
    now: datetime,
    evidence: str,
    sites: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], list[Outcome]]:
    """Return the ``add`` decisions that the matrix gives, and the outcome of each host."""

    now = now.astimezone(UTC)
    sites = sites or {}
    outcomes = sorted(_count(harms, sites, now).values(), key=lambda o: o.host)
    decisions: dict[str, Any] = {"reviewed": now.date().isoformat(), "evidence": evidence}
    added: dict[str, Any] = {}
    for outcome in outcomes:
        outcome.rows = _match(outcome)
        if not outcome.rows:
            continue
        record = registry["nodes"].get(outcome.host)
        current = set(record["classes"]) if record else set()
        wanted = {row.klass for row in outcome.rows}
        if "unusable" in current:
            wanted.discard("unstable")
        missing = sorted(wanted - current)
        holds = sorted(
            {p for h in outcome.counted if h.kind == "workload" for p in h.profiles}
            - set(record.get("holds") or [] if record else [])
        )
        if not missing and not holds:
            continue
        due = now.date() + timedelta(days=min(row.days for row in outcome.rows))
        if record:
            due = min(due, date.fromisoformat(record["review_due"]))
        entry: dict[str, Any] = {
            "classes": missing,
            "reason": _reason(outcome),
            "review_due": due.isoformat(),
            "evidence": sorted({harm.evidence for harm in outcome.counted}),
        }
        if holds:
            entry["holds"] = holds
        added[outcome.host] = entry
    if added:
        decisions["add"] = added
    return decisions, outcomes


def review(
    registry: Mapping[str, Any],
    rule_rows: Iterable[Mapping[str, Any]],
    harms: Sequence[Harm],
    reviewed: date,
    evidence: str,
    sites: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Return keep and release decisions for due records of the class ``unstable`` alone."""

    now = datetime.combine(reviewed, datetime.max.time(), tzinfo=UTC)
    outcomes = _count(harms, sites or {}, now)
    keep: dict[str, Any] = {}
    release: list[str] = []
    left: list[str] = []
    for row in rule_rows:
        host, record = row["node"], registry["nodes"].get(row["node"])
        if record is None or date.fromisoformat(record["review_due"]) > reviewed:
            continue
        if record["classes"] != ["unstable"]:
            left.append(f"{host}: classes {record['classes']} keep the probe review")
            continue
        since = date.fromisoformat(record["last_reviewed"] or record["review_due"])
        outcome = outcomes.get(host, Outcome(host))
        new = [harm for harm in outcome.counted if harm.at.date() >= since]
        if row["passes"] and not new:
            release.append(host)
            continue
        last = record["last_reviewed"]
        period = (date.fromisoformat(record["review_due"]) - date.fromisoformat(last)).days
        days = min(2 * period if last else 7, MAX_PERIOD)
        why = [] if row["passes"] else [f"{row['minutes']} not-Ready minutes in 7 days"]
        why += [
            f"{harm.kind} at {harm.at:%H:%M} UTC on {harm.at:%B} {harm.at.day}" for harm in new
        ]
        keep[host] = {
            "reason": f"Decision matrix review: {'; '.join(why)}. Next period {days} days.",
            "review_due": (reviewed + timedelta(days=days)).isoformat(),
        }
    decisions: dict[str, Any] = {"reviewed": reviewed.isoformat(), "evidence": evidence}
    if keep:
        decisions["keep"] = keep
    if release:
        decisions["release"] = release
    return decisions, left


def read_harms(paths: Iterable[Path]) -> list[Harm]:
    """Read every harm of the named ``harms.json`` files."""

    harms = []
    for path in paths:
        harms += [Harm.parse(entry) for entry in json.loads(path.read_text())["harms"]]
    return harms


def read_sites(nodes_json: Path | None) -> dict[str, str]:
    """Return the zone label of each node, from a saved node list or a live read."""

    if nodes_json is not None:
        text = nodes_json.read_text()
    else:
        text = subprocess.run(
            ["kubectl", "get", "nodes", "-o", "json"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    zone = "topology.kubernetes.io/zone"
    return {
        item["metadata"]["name"]: item["metadata"].get("labels", {}).get(zone, "")
        for item in json.loads(text)["items"]
    }


def report(outcomes: Sequence[Outcome]) -> list[str]:
    """Return one line for each host, and one for each harm that was left out."""

    lines = []
    for outcome in outcomes:
        rows = ", ".join(f"{row.name}→{row.klass}" for row in outcome.rows) or "no row"
        lines.append(f"{outcome.host}: {len(outcome.counted)} counted, {rows}")
        lines += [
            f"  left out {harm.kind} at {harm.at:%Y-%m-%d %H:%M} ({harm.workload}): {why}"
            for harm, why in outcome.left_out
        ]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    """Write the decisions of ``add`` or ``review`` for ``k8s.nodes.review_record``."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=["add", "review"])
    parser.add_argument(
        "--harms", type=Path, nargs="*", help="Default: tmp/tasks/*/*/harms.json"
    )
    parser.add_argument("--now", help="UTC time of the decision, ISO 8601. Default: now")
    parser.add_argument("--rule", type=Path, help="review_time_rule --out file, for review")
    parser.add_argument("--nodes", type=Path, help="Saved kubectl get nodes -o json")
    parser.add_argument("--evidence", required=True, help="Record of this decision")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, required=True, help="Decisions file to write")
    args = parser.parse_args(argv)
    # Dates are UTC days, as the registry and our records give them.
    now = datetime.fromisoformat(args.now).astimezone(UTC) if args.now else datetime.now(UTC)
    paths = (
        args.harms if args.harms is not None else sorted(ROOT.glob("tmp/tasks/*/*/harms.json"))
    )
    harms, sites, registry = (
        read_harms(paths),
        read_sites(args.nodes),
        read_json(args.manifest),
    )
    if args.step == "add":
        decisions, outcomes = add(registry, harms, now, args.evidence, sites)
        lines = report(outcomes)
    else:
        if args.rule is None:
            parser.error("review needs --rule")
        rule = json.loads(args.rule.read_text())
        decisions, lines = review(
            registry,
            rule["rows"],
            harms,
            date.fromisoformat(rule["due"]),
            args.evidence,
            sites,
        )
    args.out.write_text(json.dumps(decisions, indent=2) + "\n")
    named = [
        *decisions.get("add", {}),
        *decisions.get("keep", {}),
        *decisions.get("release", []),
    ]
    lines.append(f"wrote {args.out}: {len(named)} records from {len(paths)} harms files")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
