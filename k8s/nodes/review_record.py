"""Write the decisions of one node review into the exclusion registry.

A decisions file names the review date, one evidence path, and a decision for each reviewed
record: keep it with a new reason and review date, trim its holds, or release it. ``add``
gives a host a new record, or new classes and holds in its record, as
``python -m k8s.nodes.decision_matrix`` writes them.

```json
{"reviewed": "2026-12-25", "evidence": "tmp/tasks/dev/node-review-1225/README.md",
 "keep": {"HOST": {"reason": "...", "review_due": "2026-12-29"}},
 "trim": {"HOST": {"reason": "...", "review_due": "2026-12-29", "holds": ["..."]}},
 "add": {"HOST": {"classes": ["unstable"], "reason": "...", "review_due": "2026-12-29",
                  "evidence": ["..."], "holds": ["..."]}},
 "release": ["HOST"]}
```

An added record gets its reason after ``Added on <Month> <day>.``, and goes at the end of the
records. A record that gains classes keeps its reason and adds ``On <Month> <day> we added the
class <name>.`` and the new reason. ``holds`` and ``evidence`` of an add are optional.

A kept or trimmed record gets its reason after the prefix ``Retain after <Month> <day>
review.``, the evidence path once, the review date as ``last_reviewed``, and the new
``review_due``. A trimmed record keeps only the named holds. A released record goes. The
command rewrites only the changed records, in the layout that Prettier gives the file, and
fails when the result holds any other change or does not load as a registry. Then
``make cluster-nodes-sync`` writes the host lists of the manifests.

This laptop command stays out of ``cluster_node_exclusions``, because our images stage that
module and each module it imports.

Example:
    python -m k8s.nodes.review_record --decisions tmp/tasks/dev/<task>/decisions.json --write
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest, sync

# The printWidth of .prettierrc. Prettier keeps a string array on one line when it fits.
WIDTH = 95
RECORD_INDENT = 4
_KEEP_KEYS = {"reason", "review_due"}
_TRIM_KEYS = _KEEP_KEYS | {"holds"}
_ADD_KEYS = {"classes", "reason", "review_due"}
_ADD_OPTIONAL = {"holds", "evidence"}
_DECISION_KEYS = {"reviewed", "evidence", "keep", "trim", "add", "release"}


def render_record(host: str, record: Mapping[str, Any], *, indent: int = RECORD_INDENT) -> str:
    """Return one node record as Prettier writes it in the registry, without a final comma."""

    def text(value: Any) -> str:
        """Return one JSON scalar as the registry writes it."""

        return json.dumps(value, ensure_ascii=False)

    pad, inner, item = " " * indent, " " * (indent + 2), " " * (indent + 4)
    lines = [f"{pad}{text(host)}: {{"]
    keys = list(record)
    for index, key in enumerate(keys):
        comma = "," if index < len(keys) - 1 else ""
        value = record[key]
        head = f"{inner}{text(key)}: "
        if not isinstance(value, list):
            lines.append(f"{head}{text(value)}{comma}")
            continue
        flat = f"{head}[{', '.join(text(entry) for entry in value)}]{comma}"
        if not value or len(flat) <= WIDTH:
            lines.append(flat)
            continue
        lines.append(f"{head}[")
        lines += [
            f"{item}{text(entry)}{',' if position < len(value) - 1 else ''}"
            for position, entry in enumerate(value)
        ]
        lines.append(f"{inner}]{comma}")
    lines.append(f"{pad}}}")
    return "\n".join(lines)


def _block(text: str, host: str) -> tuple[int, int]:
    """Return the start and end of one record block in the registry text."""

    nodes_at = text.index('\n  "nodes": {')
    start = text.index(f"\n{' ' * RECORD_INDENT}{json.dumps(host)}: {{", nodes_at) + 1
    end = text.index(f"\n{' ' * RECORD_INDENT}}}", start) + RECORD_INDENT + 2
    return start, end


def expected_registry(data: Mapping[str, Any], decisions: Mapping[str, Any]) -> dict[str, Any]:
    """Return the registry after the decisions, or raise ValueError for an unsafe decision."""

    extra = set(decisions) - _DECISION_KEYS
    if extra or not {"reviewed", "evidence"} <= set(decisions):
        raise ValueError(f"Decisions need reviewed and evidence, and no other keys: {extra}")
    reviewed = date.fromisoformat(decisions["reviewed"])
    evidence = str(decisions["evidence"]).strip()
    keep = dict(decisions.get("keep", {}))
    trim = dict(decisions.get("trim", {}))
    release = list(decisions.get("release", []))
    added = dict(decisions.get("add", {}))
    if not evidence:
        raise ValueError("Decisions need an evidence path")
    named = list(keep) + list(trim) + list(added) + release
    if len(named) != len(set(named)):
        raise ValueError("Each host takes one decision")
    if not named:
        raise ValueError("Decisions name no host")
    result = deepcopy(dict(data))
    nodes = result["nodes"]
    missing = sorted(set(named) - set(nodes) - set(added))
    if missing:
        raise ValueError(f"No registry record for {', '.join(missing)}")
    prefix = f"Retain after {reviewed:%B} {reviewed.day} review. "
    for host, decision in {**keep, **trim}.items():
        wanted = _TRIM_KEYS if host in trim else _KEEP_KEYS
        if set(decision) != wanted:
            raise ValueError(f"{host} needs exactly {sorted(wanted)}")
        reason = str(decision["reason"]).strip()
        if not reason or reason.startswith("Retain after"):
            raise ValueError(f"{host} needs a reason without the Retain prefix")
        due = date.fromisoformat(decision["review_due"])
        if due <= reviewed:
            raise ValueError(f"{host} needs a review date after {reviewed}")
        record = nodes[host]
        record["reason"] = prefix + reason
        if evidence not in record["evidence"]:
            record["evidence"].append(evidence)
        record["last_reviewed"] = reviewed.isoformat()
        record["review_due"] = due.isoformat()
        if host in trim:
            holds, current = decision["holds"], record.get("holds")
            if current is None:
                raise ValueError(f"{host} has no holds to trim")
            if not holds or len(set(holds)) != len(holds) or not set(holds) < set(current):
                raise ValueError(f"{host} must keep a smaller, non-empty part of its holds")
            record["holds"] = [hold for hold in current if hold in holds]
    for host in release:
        del nodes[host]
    day = f"{reviewed:%B} {reviewed.day}"
    for host, decision in added.items():
        if not _ADD_KEYS <= set(decision) <= _ADD_KEYS | _ADD_OPTIONAL:
            raise ValueError(
                f"{host} needs {sorted(_ADD_KEYS)}, and may have holds and evidence"
            )
        classes, holds = list(decision["classes"]), list(decision.get("holds", []))
        reason = str(decision["reason"]).strip()
        due = date.fromisoformat(decision["review_due"])
        unknown = set(classes) - set(result["classes"])
        if (
            len(set(classes)) != len(classes)
            or unknown
            or not (classes or holds)
            or not reason
        ):
            raise ValueError(f"{host} needs known new classes or holds, and a reason")
        if due <= reviewed:
            raise ValueError(f"{host} needs a review date after {reviewed}")
        paths = [*decision.get("evidence", []), evidence]
        record = nodes.get(host)
        if record is None:
            record = nodes[host] = {"reason": f"Added on {day}. {reason}", "evidence": []}
            record["classes"] = []
        else:
            if set(classes) & set(record["classes"]) or set(holds) & set(
                record.get("holds", [])
            ):
                raise ValueError(f"{host} already has a class or hold of the add")
            names = " and ".join(classes) or "holds"
            record["reason"] += f" On {day} we added the class {names}. {reason}"
        record["evidence"] += [
            path for path in dict.fromkeys(paths) if path not in record["evidence"]
        ]
        record["last_reviewed"] = reviewed.isoformat()
        record["review_due"] = due.isoformat()
        record["classes"] = [
            name for name in result["classes"] if name in {*record["classes"], *classes}
        ]
        if holds or "holds" in record:
            record["holds"] = [*record.get("holds", []), *holds]
        # Keep the key order of the registry records.
        order = ["reason", "evidence", "last_reviewed", "review_due", "classes", "holds"]
        nodes[host] = {key: record[key] for key in order if key in record}
    return result


def apply_review(text: str, decisions: Mapping[str, Any]) -> str:
    """Return the registry text with the decisions, changing only the records they name.

    Raises:
        ValueError: If a decision is unsafe, or the text edit changed anything else.
    """

    data = json.loads(text)
    expected = expected_registry(data, decisions)
    updated = text
    existing = [host for host in decisions.get("add", {}) if host in data["nodes"]]
    for host in [*decisions.get("keep", {}), *decisions.get("trim", {}), *existing]:
        start, end = _block(updated, host)
        updated = (
            updated[:start] + render_record(host, expected["nodes"][host]) + updated[end:]
        )
    for host in decisions.get("release", []):
        start, end = _block(updated, host)
        if updated[end] == ",":
            updated = updated[:start] + updated[end + 2 :]
        else:
            # The last record has no comma, so the record before it gives up its own.
            updated = updated[: start - 2] + updated[end:]
    new = [host for host in decisions.get("add", {}) if host not in data["nodes"]]
    if new:
        # The records end at the last record block, closed by the nodes object.
        last = list(json.loads(updated)["nodes"])[-1]
        _start, end = _block(updated, last)
        blocks = "".join(f",\n{render_record(host, expected['nodes'][host])}" for host in new)
        updated = updated[:end] + blocks + updated[end:]
    if json.loads(updated) != expected:
        raise ValueError("The text edit changed more than the decisions")
    return updated


def record(manifest: Path, decisions_path: Path, *, root: Path, write: bool) -> list[str]:
    """Apply a decisions file to the registry, and return the lines of a report.

    Without ``write`` the registry stays as it is. The edited text must load as a registry.
    After a write, the report names the files that ``make cluster-nodes-sync`` will change.
    """

    decisions = json.loads(decisions_path.read_text())
    updated = apply_review(manifest.read_text(), decisions)
    with tempfile.TemporaryDirectory() as folder:
        candidate = Path(folder) / "cluster-node-exclusions.json"
        candidate.write_text(updated)
        load_manifest(candidate)
    counts = {key: len(decisions.get(key, [])) for key in ("keep", "trim", "add", "release")}
    lines = [
        f"kept {counts['keep']}, trimmed {counts['trim']}, added {counts['add']},"
        f" released {counts['release']}"
    ]
    if not write:
        return [*lines, f"dry run: {manifest} unchanged; add --write"]
    manifest.write_text(updated)
    stale = sync(load_manifest(manifest), root, write=False, manifest=manifest)
    lines.append(f"wrote {manifest}")
    if stale:
        lines.append("run make cluster-nodes-sync, which changes: " + ", ".join(stale))
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``record`` with the arguments of the command line, and print its report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--decisions", type=Path, required=True, help="Review decisions JSON")
    parser.add_argument("--manifest", type=Path, default=MANIFEST, help="Registry to edit")
    parser.add_argument("--root", type=Path, default=ROOT, help="Checkout of the manifests")
    parser.add_argument("--write", action="store_true", help="Write the registry")
    args = parser.parse_args(argv)
    for line in record(args.manifest, args.decisions, root=args.root, write=args.write):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
