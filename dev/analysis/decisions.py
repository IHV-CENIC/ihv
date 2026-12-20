"""Keep the review decisions of the analysis reports in one tracked JSON Lines log.

Each line of the log is one decision about one subject of a report, such as one orphan of
``orphans.jsonl``. The log only grows. A later line for the same subject replaces the earlier
line, and the earlier line stays as history. Git tracks the log, so a decision stays settled
in each later run and in each clone.

A decision about an orphan stays settled while the orphan keeps its category and the source
hash of its code. When either one changes, the orphan needs a review again.

Each decision starts as ``proposed``. A decision of a kind in ``CHANGES_CODE`` waits for our
approval before any code changes, and ``approve`` records that approval. Run these commands
from the repository root::

    python3 -m dev.analysis.decisions record SUBJECT... --decision keep --reason TEXT
    python3 -m dev.analysis.decisions approve SUBJECT...
    python3 -m dev.analysis.decisions summary

``summary`` writes ``decisions.md`` to the output folder and prints the counts.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
import sys
from typing import Any

from dev.analysis.code_index import ROOT, parse_command, read_jsonl, read_manifest, write_jsonl

REPORT = "orphans"

DECISION_KINDS = {
    "keep": "The code stays. The report cannot see how it runs, or we want it as it is.",
    "remove": "Delete the code, and the tests that only test it.",
    "move": "Move the code to its only user, such as the test support code.",
    "wire": "Call the code where it must run, because a call is missing.",
    "fix-index": "The index misses a reference that it can find. Fix the index.",
}

# These kinds change code, so a decision of one of them waits for our approval.
CHANGES_CODE = ("remove", "move", "wire", "fix-index")

LatestDecisions = Mapping[tuple[str, str], Mapping[str, Any]]


def load_decisions(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Return the latest decision for each report and subject of the log.

    Args:
        path: The decisions log. A missing log holds no decision.

    Returns:
        The latest record of each ``(report, subject)`` pair.
    """

    if not path.exists():
        return {}
    return {(row["report"], row["subject"]): row for row in read_jsonl(path)}


def record_decisions(
    log: Path,
    output: Path,
    subjects: Sequence[str],
    *,
    decision: str,
    reason: str,
    today: date,
) -> list[dict[str, Any]]:
    """Add one ``proposed`` decision for each orphan, with the facts that the review used.

    Args:
        log: The decisions log.
        output: The folder of the index and of ``orphans.jsonl``.
        subjects: Symbol IDs of current orphans.
        decision: One of ``DECISION_KINDS``.
        reason: The evidence for the decision.
        today: The date of the decision.

    Returns:
        The new records, in the order of ``subjects``.

    Raises:
        ValueError: If the decision is unknown, the reason is empty, a subject is not a
            current orphan, or the index no longer holds a subject. The log then stays as it
            was.
    """

    if decision not in DECISION_KINDS:
        kinds = ", ".join(DECISION_KINDS)
        raise ValueError(f"unknown decision {decision!r}; use one of {kinds}")
    if not reason.strip():
        raise ValueError("a decision needs a reason")
    orphans = _orphans(output)
    unknown = [subject for subject in subjects if subject not in orphans]
    if unknown:
        raise ValueError(f"not a current orphan: {', '.join(unknown)}")
    commit = read_manifest(output)["commit"]
    symbols = _symbols(output)
    stale = [subject for subject in subjects if subject not in symbols]
    if stale:
        raise ValueError(
            f"the index does not hold {', '.join(stale)}; run code_index and orphans again"
        )
    rows = [
        {
            "report": REPORT,
            "subject": subject,
            "category": orphans[subject]["category"],
            "source_hash": symbols[subject]["source_hash"],
            "commit": commit,
            "decision": decision,
            "status": "proposed",
            "reason": reason.strip(),
            "date": today.isoformat(),
        }
        for subject in subjects
    ]
    write_jsonl(log, rows, append=True)
    return rows


def approve_decisions(
    log: Path, output: Path, subjects: Sequence[str], *, today: date
) -> list[dict[str, Any]]:
    """Add an approved copy of the latest decision of each orphan.

    We approve only a decision about the current code. When the category or the code of an
    orphan changed after its decision, the orphan needs a review again.

    Args:
        log: The decisions log.
        output: The folder of the index and of ``orphans.jsonl``.
        subjects: Symbol IDs of orphans with a decision.
        today: The date of the approval.

    Returns:
        The new records, in the order of ``subjects``.

    Raises:
        ValueError: If a subject has no decision, or if its decision does not settle the
            current orphan. The log then stays as it was.
    """

    latest = load_decisions(log)
    missing = [subject for subject in subjects if (REPORT, subject) not in latest]
    if missing:
        raise ValueError(f"no decision to approve: {', '.join(missing)}")
    orphans = _orphans(output)
    symbols = _symbols(output)
    stale = [
        subject
        for subject in subjects
        if subject not in orphans or _state(orphans[subject], symbols, latest) != "settled"
    ]
    if stale:
        raise ValueError(
            f"the decision is older than the code or the report of {', '.join(stale)}; "
            "review it again"
        )
    rows = [
        {**latest[REPORT, subject], "status": "approved", "date": today.isoformat()}
        for subject in subjects
    ]
    write_jsonl(log, rows, append=True)
    return rows


def pending_orphans(
    orphans: Iterable[dict[str, Any]],
    symbols: Mapping[str, Mapping[str, Any]],
    decisions: LatestDecisions,
) -> list[dict[str, Any]]:
    """Return the orphans that no decision settles, in their report order."""

    return [row for row in orphans if _state(row, symbols, decisions) != "settled"]


def summary_markdown(
    orphans: Sequence[dict[str, Any]],
    symbols: Mapping[str, Mapping[str, Any]],
    decisions: LatestDecisions,
) -> str:
    """Return a Markdown summary of the orphan decisions.

    The summary counts the orphans that need a review, and those whose category or code
    changed after their decision. It also counts the closed decisions, whose subject is no
    longer an orphan, and the settled decisions that wait for our approval. Then it lists
    each decision with its status and reason, grouped by decision.
    """

    state = {row["symbol_id"]: _state(row, symbols, decisions) for row in orphans}
    counts = Counter(state.values())
    ours = {subject: row for (report, subject), row in decisions.items() if report == REPORT}
    closed = [subject for subject in ours if subject not in state]
    waiting = [
        subject
        for subject, row in ours.items()
        if state.get(subject) == "settled"
        and row["decision"] in CHANGES_CODE
        and row["status"] == "proposed"
    ]
    lines = [
        "# Orphan decisions",
        "",
        f"- Orphans: {len(orphans)}",
        f"- Pending: {counts['new'] + counts['changed']}",
        f"- Changed since the decision: {counts['changed']}",
        f"- Closed: {len(closed)}",
        f"- Waiting for our approval: {len(waiting)}",
    ]
    for name, meaning in DECISION_KINDS.items():
        rows = [row for row in ours.values() if row["decision"] == name]
        if not rows:
            continue
        lines += ["", f"## {name} ({len(rows)})", "", meaning, ""]
        lines += [
            "| Subject | Status | Category | State | Reason |",
            "| --- | --- | --- | --- | --- |",
        ]
        for row in sorted(rows, key=lambda item: item["subject"]):
            cells = [f"`{row['subject']}`", row["status"], row["category"]]
            cells.append(state.get(row["subject"], "closed"))
            cells.append(row["reason"].replace("|", "\\|"))
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Record, approve, or summarize decisions, as the module docstring describes.

    Returns:
        0 on success, or 2 when the input is not valid.
    """

    def add_arguments(parser: argparse.ArgumentParser) -> None:
        commands = parser.add_subparsers(dest="command", required=True)
        record = commands.add_parser("record", help="record one decision for orphans")
        record.add_argument("subjects", nargs="+")
        record.add_argument("--decision", required=True, choices=list(DECISION_KINDS))
        record.add_argument("--reason", required=True)
        approve = commands.add_parser("approve", help="approve the latest decisions")
        approve.add_argument("subjects", nargs="+")
        commands.add_parser("summary", help="write decisions.md and print the counts")

    config, output, args = parse_command(argv, __doc__.split("\n", 1)[0], add_arguments)
    log = ROOT / config.decisions_path
    try:
        if args.command == "record":
            rows = record_decisions(
                log,
                output,
                args.subjects,
                decision=args.decision,
                reason=args.reason,
                today=date.today(),
            )
            print(f"recorded {len(rows)} {args.decision} decisions in {log}")
        elif args.command == "approve":
            rows = approve_decisions(log, output, args.subjects, today=date.today())
            print(f"approved {len(rows)} decisions in {log}")
        else:
            orphans = read_jsonl(output / "orphans.jsonl")
            text = summary_markdown(orphans, _symbols(output), load_decisions(log))
            (output / "decisions.md").write_text(text, encoding="utf-8")
            print("\n".join(line for line in text.splitlines() if line.startswith("- ")))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


def _orphans(output: Path) -> dict[str, dict[str, Any]]:
    """Return the records of ``orphans.jsonl`` by symbol ID."""

    return {row["symbol_id"]: row for row in read_jsonl(output / "orphans.jsonl")}


def _symbols(output: Path) -> dict[str, dict[str, Any]]:
    """Return the symbol records of the index by symbol ID, after the schema check."""

    read_manifest(output)
    return {row["symbol_id"]: row for row in read_jsonl(output / "symbols.jsonl")}


def _state(
    orphan: Mapping[str, Any],
    symbols: Mapping[str, Mapping[str, Any]],
    decisions: LatestDecisions,
) -> str:
    """Return ``new``, ``changed``, or ``settled`` for one orphan."""

    decision = decisions.get((REPORT, orphan["symbol_id"]))
    if decision is None:
        return "new"
    current_hash = symbols.get(orphan["symbol_id"], {}).get("source_hash")
    if decision["category"] != orphan["category"] or decision["source_hash"] != current_hash:
        return "changed"
    return "settled"


if __name__ == "__main__":
    raise SystemExit(main())
