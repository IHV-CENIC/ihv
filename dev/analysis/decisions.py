"""Keep the review decisions of the analysis reports in one tracked JSON Lines log.

Each line of the log is one decision about one subject of a report. The log only grows. A
later line for the same subject replaces the earlier line, and the earlier line stays as
history. Git tracks the log, so a decision stays settled in each later run and in each clone.

Two reports take decisions. Each decision holds the facts that settled it, and a change of
one of these facts makes the subject pending again:

- ``orphans``: the subject is the symbol ID of an orphan of ``orphans.jsonl``. The facts are
  the category of the orphan and the code hash of the symbol. The code hash leaves out the
  format, the comments, and the docstrings, so an edit of only these keeps a decision.
- ``duplicates``: the subject is the symbol ID of one member of a group of
  ``duplicates.jsonl``. The fact is the body hash of the member. A new member of its group does
  not change it. The group ID is not a key, because it changes when a member joins the group.

A move gives code a new symbol ID, and its decision carries over by default. The decision of a
subject that the index no longer holds carries to a current subject without a decision when
the code hash of the orphan, or the body hash of the member, matches. The match must be one
such decision and one such subject. The subject takes the decision with its old facts and
``carried_from``, so a fact that the move changed, such as the category, still makes the
subject pending. A carried ``remove`` waits for our approval again, because the same code can
come back after a removal. A subject that left the report but stays in the index keeps its
decision.

Each decision starts as ``proposed``. A decision of a kind that changes code waits for our
approval before any code changes, and ``approve`` records that approval. ``approve --closed``
records an approval that we gave before a change but did not log, for a subject that left the
report. Run these commands from the repository root::

    python3 -m dev.analysis.decisions record SUBJECT... --decision keep --reason TEXT
    python3 -m dev.analysis.decisions record SUBJECT... --report duplicates \\
        --decision merge --reason TEXT
    python3 -m dev.analysis.decisions approve SUBJECT... [--report duplicates] [--closed]
    python3 -m dev.analysis.decisions summary

``summary`` writes ``decisions.md`` to the output folder, with one section for each report
that has a file there, and prints the counts. Each command checks each line of the log when it
reads it. A line that is not a decision of a known report stops the command with its number.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import sys
from typing import Any

from dev.analysis.records import ROOT, parse_command, read_jsonl, read_manifest, write_jsonl

DECISION_KINDS = {
    "keep": "The code stays. The report cannot see how it runs, or we want it as it is.",
    "remove": "Delete the code, and the tests that only test it.",
    "move": "Move the code to its only user, such as the test support code.",
    "wire": "Call the code where it must run, because a call is missing.",
    "fix-index": "The index misses a reference that it can find. Fix the index.",
}

# These kinds change code, so a decision of one of them waits for our approval.
CHANGES_CODE = ("remove", "move", "wire", "fix-index")

# A carried decision names the subject that it came from with this key.
_CARRIED_FROM = "carried_from"
# A carried decision of these kinds waits for our approval again, because the same code can
# come back after we remove it.
_DELETES_CODE = ("remove",)

# Each line of the log holds these keys, with the facts of its report.
_LINE_KEYS = ("report", "subject", "decision", "status", "reason", "date", "commit")
_STATUSES = ("proposed", "approved")

LatestDecisions = Mapping[tuple[str, str], Mapping[str, Any]]
# The facts of each current subject of one report, by subject.
SubjectFacts = dict[str, dict[str, Any]]


@dataclass(frozen=True)
class _Report:
    """The decisions of one report, and the facts that settle them.

    Attributes:
        title: The heading of the report in the summary.
        noun: The name of one subject in an error.
        count_label: The name of the subject count in the summary.
        file: The report file in the output folder.
        kinds: The decision kinds and their meanings.
        changes_code: The kinds that wait for our approval.
        identity: The fact, one of ``facts``, that stays the same when the code moves.
        facts: The facts that a decision keeps. A change of one makes the subject pending.
        columns: The facts that the summary shows.
        read: Returns the facts of each current subject, from the output folder. A fact is
            ``None`` when the index no longer holds the subject, and ``record`` refuses it.
    """

    title: str
    noun: str
    count_label: str
    file: str
    kinds: Mapping[str, str]
    changes_code: tuple[str, ...]
    identity: str
    facts: tuple[str, ...]
    columns: tuple[str, ...]
    read: Callable[[Path], SubjectFacts]

    def waits_for_approval(self, decision: Mapping[str, Any]) -> bool:
        """Tell whether a decision changes code and the log has no approval of it."""

        return decision["decision"] in self.changes_code and decision["status"] == "proposed"


def load_decisions(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Return the latest decision for each report and subject of the log.

    Args:
        path: The decisions log. A missing log holds no decision.

    Returns:
        The latest record of each ``(report, subject)`` pair.

    Raises:
        ValueError: If a line is not a decision of a known report. The message names the file
            and the line number.
    """

    if not path.exists():
        return {}
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = _decision_line(line)
            except ValueError as error:
                raise ValueError(
                    f"{path}:{number}: {error}. Fix or remove the line"
                ) from error
            latest[(row["report"], row["subject"])] = row
    return latest


def current_decisions(log: Path, output: Path) -> LatestDecisions:
    """Return the latest decisions, and carry each decision of moved code to its new ID.

    The module docstring describes when a decision carries over. A carried decision is a copy
    of the old one under the new symbol ID, with ``carried_from``. The log stays as it was.

    Args:
        log: The decisions log.
        output: The folder of the index and of the report files. A report without a file
            there carries nothing.

    Raises:
        ValueError: If a line of the log is not a decision of a known report.
    """

    decisions: LatestDecisions = load_decisions(log)
    reports = [name for name, spec in REPORTS.items() if (output / spec.file).exists()]
    indexed = set(_symbols(output)) if reports else set()
    for report in reports:
        decisions = _carry(report, REPORTS[report].read(output), indexed, decisions)
    return decisions


def _carry(
    report: str, current: SubjectFacts, indexed: set[str], decisions: LatestDecisions
) -> LatestDecisions:
    """Return the decisions, with a carried copy for each current subject that moved."""

    identity = REPORTS[report].identity
    ours = _report_rows(report, decisions)
    given = _moved_from(ours.values())
    gone: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for subject, row in ours.items():
        if subject not in current and subject not in indexed and subject not in given:
            gone[row[identity]].append(row)
    undecided = {subject: facts for subject, facts in current.items() if subject not in ours}
    matches = Counter(facts[identity] for facts in undecided.values())
    carried = dict(decisions)
    for subject, facts in undecided.items():
        old = gone.get(facts[identity], [])
        if len(old) == 1 and matches[facts[identity]] == 1:
            row = {**old[0], "subject": subject, _CARRIED_FROM: old[0]["subject"]}
            if row["decision"] in _DELETES_CODE:
                row["status"] = "proposed"
            carried[report, subject] = row
    return carried


def _report_rows(report: str, decisions: LatestDecisions) -> dict[str, Mapping[str, Any]]:
    """Return the decisions of one report by subject."""

    return {subject: row for (name, subject), row in decisions.items() if name == report}


def _moved_from(rows: Iterable[Mapping[str, Any]]) -> set[str]:
    """Return the subjects that gave their decision to moved code."""

    return {row[_CARRIED_FROM] for row in rows if _CARRIED_FROM in row}


def _decision_line(line: str) -> dict[str, Any]:
    """Return the decision of one log line, after a check of its keys and values."""

    try:
        row = json.loads(line)
    except json.JSONDecodeError:
        row = None
    if not isinstance(row, dict):
        raise ValueError("the line is not a JSON object")
    missing = [key for key in _LINE_KEYS if key not in row]
    if missing:
        raise ValueError(f"no {', '.join(missing)}")
    not_text = [key for key in _LINE_KEYS if not isinstance(row[key], str)]
    if not_text:
        raise ValueError(f"{', '.join(not_text)} is not text")
    report = row["report"]
    if report not in REPORTS:
        raise ValueError(f"unknown report {report!r}")
    spec = REPORTS[report]
    missing = [fact for fact in spec.facts if fact not in row]
    if missing:
        raise ValueError(f"no {', '.join(missing)}")
    if row["decision"] not in spec.kinds:
        raise ValueError(f"unknown decision {row['decision']!r} for the {report} report")
    if row["status"] not in _STATUSES:
        raise ValueError(f"unknown status {row['status']!r}")
    return row


def record_decisions(
    log: Path,
    output: Path,
    subjects: Sequence[str],
    *,
    decision: str,
    reason: str,
    today: date,
    report: str = "orphans",
) -> list[dict[str, Any]]:
    """Add one ``proposed`` decision for each subject, with the facts that the review used.

    Args:
        log: The decisions log.
        output: The folder of the index and of the report file.
        subjects: Symbol IDs of current subjects of the report.
        decision: One of the decision kinds of the report.
        reason: The evidence for the decision.
        today: The date of the decision.
        report: ``orphans`` or ``duplicates``.

    Returns:
        The new records, in the order of ``subjects``.

    Raises:
        ValueError: If the report or the decision is unknown, the reason is empty, a subject
            is not current, or the index no longer holds a subject. The log then stays as it
            was.
    """

    spec = _report(report)
    if decision not in spec.kinds:
        kinds = ", ".join(spec.kinds)
        raise ValueError(f"unknown decision {decision!r}; use one of {kinds}")
    if not reason.strip():
        raise ValueError("a decision needs a reason")
    current = spec.read(output)
    unknown = [subject for subject in subjects if subject not in current]
    if unknown:
        raise ValueError(f"not a current {spec.noun}: {', '.join(unknown)}")
    stale = [subject for subject in subjects if None in current[subject].values()]
    if stale:
        raise ValueError(
            f"the index does not hold {', '.join(stale)}; run code_index and {report} again"
        )
    commit = read_manifest(output)["commit"]
    rows = [
        {
            "report": report,
            "subject": subject,
            **current[subject],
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
    log: Path,
    output: Path,
    subjects: Sequence[str],
    *,
    today: date,
    report: str = "orphans",
    closed: bool = False,
) -> list[dict[str, Any]]:
    """Add an approved copy of the latest decision of each subject.

    We approve only a decision about the current code. When a fact of a subject changed
    after its decision, the subject needs a review again. A closed subject is no longer in the
    report, so it has no facts to check. We approve it only with ``closed``, when we gave the
    approval before the change and did not log it. So ``closed`` takes only a code change that
    waits for approval.

    Args:
        log: The decisions log.
        output: The folder of the index and of the report file.
        subjects: Symbol IDs of subjects with a decision.
        today: The date of the approval.
        report: ``orphans`` or ``duplicates``.
        closed: Approve closed code changes that wait for approval, and only those.

    Returns:
        The new records, in the order of ``subjects``.

    Raises:
        ValueError: If the report is unknown, or a subject has no decision. Without
            ``closed``, also if a subject left the report or its decision does not settle the
            current subject. With ``closed``, also if a subject is still in the report, or its
            decision changes no code or has an approval. The log then stays as it was.
    """

    latest = current_decisions(log, output)
    missing = [subject for subject in subjects if (report, subject) not in latest]
    if missing:
        raise ValueError(f"no decision to approve: {', '.join(missing)}")
    states = subject_states(report, output, latest)
    current = [subject for subject in subjects if subject in states]
    gone = [subject for subject in subjects if subject not in states]
    if closed:
        if current:
            raise ValueError(
                f"still in the report: {', '.join(current)}; approve without --closed"
            )
        spec = _report(report)
        other = [
            subject for subject in gone if not spec.waits_for_approval(latest[report, subject])
        ]
        if other:
            raise ValueError(
                "--closed takes only a code change that waits for approval, "
                f"not {', '.join(other)}"
            )
    elif gone:
        raise ValueError(
            f"left the report: {', '.join(gone)}; use --closed only for an approval we gave "
            "before the change"
        )
    stale = [subject for subject in current if states[subject] != "settled"]
    if stale:
        raise ValueError(
            f"the decision is older than the code or the report of {', '.join(stale)}; "
            "review it again"
        )
    rows = [
        {**latest[report, subject], "status": "approved", "date": today.isoformat()}
        for subject in subjects
    ]
    write_jsonl(log, rows, append=True)
    return rows


def subject_states(report: str, output: Path, decisions: LatestDecisions) -> dict[str, str]:
    """Return ``new``, ``changed``, or ``settled`` for each current subject of one report.

    Raises:
        ValueError: If the report is unknown.
    """

    return _states(report, _report(report).read(output), decisions)


def pending_orphans(
    orphans: Iterable[dict[str, Any]],
    symbols: Mapping[str, Mapping[str, Any]],
    decisions: LatestDecisions,
) -> list[dict[str, Any]]:
    """Return the orphans that no decision settles, in their report order."""

    spec = REPORTS["orphans"]
    return [
        row
        for row in orphans
        if _state(
            spec, decisions.get(("orphans", row["symbol_id"])), _orphan_facts(row, symbols)
        )
        != "settled"
    ]


def summary_text(output: Path, decisions: LatestDecisions) -> str:
    """Return the Markdown summary of the decisions of each report with a file in ``output``.

    Each section counts the current subjects, those that need a review, and those whose
    facts changed after their decision. It also counts the closed decisions, whose subject is
    no longer in the report, and the closed code changes that have no approval in the log.
    Then it counts the current subjects with a decision that carried over after a move, and
    the settled decisions that wait for our approval. It lists each decision with its status
    and reason, grouped by decision. Give the decisions of ``current_decisions``, so that a
    decision of moved code is not closed.

    Raises:
        ValueError: If no report file is in ``output``.
    """

    names = [name for name, spec in REPORTS.items() if (output / spec.file).exists()]
    if not names:
        raise ValueError(f"no report in {output}; run orphans or duplicates first")
    return "\n".join(_section(name, REPORTS[name].read(output), decisions) for name in names)


def main(argv: Sequence[str] | None = None) -> int:
    """Record, approve, or summarize decisions, as the module docstring describes.

    Returns:
        0 on success, or 2 when the input is not valid.
    """

    def add_arguments(parser: argparse.ArgumentParser) -> None:
        commands = parser.add_subparsers(dest="command", required=True)
        record = commands.add_parser("record", help="record one decision for subjects")
        record.add_argument("subjects", nargs="+")
        record.add_argument("--report", choices=list(REPORTS), default="orphans")
        record.add_argument(
            "--decision",
            required=True,
            help=". ".join(
                f"{name}: {', '.join(spec.kinds)}" for name, spec in REPORTS.items()
            ),
        )
        record.add_argument("--reason", required=True)
        approve = commands.add_parser("approve", help="approve the latest decisions")
        approve.add_argument("subjects", nargs="+")
        approve.add_argument("--report", choices=list(REPORTS), default="orphans")
        approve.add_argument(
            "--closed",
            action="store_true",
            help="approve closed code changes, after an approval we did not log",
        )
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
                report=args.report,
            )
            print(f"recorded {len(rows)} {args.decision} decisions in {log}")
        elif args.command == "approve":
            rows = approve_decisions(
                log,
                output,
                args.subjects,
                today=date.today(),
                report=args.report,
                closed=args.closed,
            )
            print(f"approved {len(rows)} decisions in {log}")
        else:
            text = summary_text(output, current_decisions(log, output))
            (output / "decisions.md").write_text(text, encoding="utf-8")
            print(
                "\n".join(line for line in text.splitlines() if line.startswith(("# ", "- ")))
            )
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


def _report(report: str) -> _Report:
    """Return the settings of one report name."""

    if report not in REPORTS:
        raise ValueError(f"unknown report {report!r}; use one of {', '.join(REPORTS)}")
    return REPORTS[report]


def _section(report: str, current: SubjectFacts, decisions: LatestDecisions) -> str:
    """Return the summary section of one report, as ``summary_text`` describes."""

    spec = REPORTS[report]
    state = _states(report, current, decisions)
    counts = Counter(state.values())
    ours = _report_rows(report, decisions)
    given = _moved_from(ours.values()) - state.keys()
    ours = {subject: row for subject, row in ours.items() if subject not in given}
    carried = [subject for subject in state if _CARRIED_FROM in ours.get(subject, {})]
    unapproved = {subject for subject, row in ours.items() if spec.waits_for_approval(row)}
    closed = [subject for subject in ours if subject not in state]
    waiting = [subject for subject in unapproved if state.get(subject) == "settled"]
    lines = [
        f"# {spec.title}",
        "",
        f"- {spec.count_label}: {len(current)}",
        f"- Pending: {counts['new'] + counts['changed']}",
        f"- Changed since the decision: {counts['changed']}",
        f"- Closed: {len(closed)}",
        f"- Closed without our approval: {len(unapproved.intersection(closed))}",
        f"- Carried over after a move: {len(carried)}",
        f"- Waiting for our approval: {len(waiting)}",
    ]
    header = ["Subject", "Status", *(column.capitalize() for column in spec.columns)]
    header += ["State", "Reason"]
    for name, meaning in spec.kinds.items():
        rows = [row for row in ours.values() if row["decision"] == name]
        if not rows:
            continue
        lines += ["", f"## {name} ({len(rows)})", "", meaning, ""]
        lines += [
            "| " + " | ".join(header) + " |",
            "| " + " | ".join("---" for _ in header) + " |",
        ]
        for row in sorted(rows, key=lambda item: item["subject"]):
            cells = [f"`{row['subject']}`", row["status"]]
            cells += [str(row.get(column, "")) for column in spec.columns]
            cells.append(state.get(row["subject"], "closed"))
            reason = row["reason"]
            if _CARRIED_FROM in row:
                reason += f" Carried over from `{row[_CARRIED_FROM]}`."
            cells.append(reason.replace("|", "\\|"))
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _states(report: str, current: SubjectFacts, decisions: LatestDecisions) -> dict[str, str]:
    """Return the state of each current subject of one report."""

    spec = REPORTS[report]
    return {
        subject: _state(spec, decisions.get((report, subject)), facts)
        for subject, facts in current.items()
    }


def _state(spec: _Report, decision: Mapping[str, Any] | None, facts: Mapping[str, Any]) -> str:
    """Return ``new``, ``changed``, or ``settled`` for one subject and its latest decision."""

    if decision is None:
        return "new"
    if any(decision.get(fact) != facts.get(fact) for fact in spec.facts):
        return "changed"
    return "settled"


def _orphan_facts(
    orphan: Mapping[str, Any], symbols: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Return the facts that settle a decision about one orphan.

    The code hash is ``None`` when the index no longer holds the orphan.
    """

    return {
        "category": orphan["category"],
        "code_hash": symbols.get(orphan["symbol_id"], {}).get("code_hash"),
    }


def _read_orphans(output: Path) -> SubjectFacts:
    """Return the facts of each orphan of ``orphans.jsonl``, after the schema check."""

    symbols = _symbols(output)
    return {
        row["symbol_id"]: _orphan_facts(row, symbols)
        for row in read_jsonl(output / "orphans.jsonl")
    }


def _read_members(output: Path) -> SubjectFacts:
    """Return the body hash of each member of ``duplicates.jsonl``, after the schema check."""

    read_manifest(output)
    return {
        member["symbol_id"]: {"body_hash": member["body_hash"]}
        for group in read_jsonl(output / "duplicates.jsonl")
        for member in group["members"]
    }


def _symbols(output: Path) -> dict[str, dict[str, Any]]:
    """Return the symbol records of the index by symbol ID, after the schema check."""

    read_manifest(output)
    return {row["symbol_id"]: row for row in read_jsonl(output / "symbols.jsonl")}


_DUPLICATE_KINDS = {
    "keep": "The copy stays. The likeness is boilerplate, or the copies must stay apart.",
    "merge": "Replace the copy with a call to one shared function that the reason names.",
    "fix-index": "The report links code that is not a copy. Fix the report.",
}

REPORTS: dict[str, _Report] = {
    "orphans": _Report(
        title="Orphan decisions",
        noun="orphan",
        count_label="Orphans",
        file="orphans.jsonl",
        kinds=DECISION_KINDS,
        changes_code=CHANGES_CODE,
        identity="code_hash",
        facts=("category", "code_hash"),
        columns=("category",),
        read=_read_orphans,
    ),
    "duplicates": _Report(
        title="Duplicate decisions",
        noun="duplicate member",
        count_label="Duplicate members",
        file="duplicates.jsonl",
        kinds=_DUPLICATE_KINDS,
        changes_code=("merge", "fix-index"),
        identity="body_hash",
        facts=("body_hash",),
        columns=(),
        read=_read_members,
    ),
}


if __name__ == "__main__":
    raise SystemExit(main())
