"""Write small review batches of the orphans and duplicates that no decision settles.

Run ``python3 -m dev.analysis.review_batches`` after ``python3 -m dev.analysis.orphans`` and
``python3 -m dev.analysis.duplicates``. The command replaces the files ``review/orphans-*.md``
in the output folder, and ``review/duplicates-*.md`` when ``duplicates.jsonl`` is there.

An orphan batch holds at most ``batch_size`` orphans and keeps the orphans of one folder
together, so a reviewer can judge related code at the same time. Each entry shows the facts of
the orphan, the test files that reach it, and its source.

A duplicate batch holds whole groups with at most ``batch_size`` pending members. A group
never splits, so a group with more pending members is a batch by itself. Each group shows all
its members with their latest decisions, and its links. Each pending member then has an entry
with its facts and its source, so a reviewer sees what the decision is judged against.

Each entry ends with the command that records a decision with
``python3 -m dev.analysis.decisions``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Container, Iterable, Mapping, Sequence
from itertools import groupby
from pathlib import Path, PurePosixPath
import sys
from typing import Any

from dev.analysis.code_index import python_code
from dev.analysis.records import (
    ROOT,
    parse_command,
    read_index,
    read_jsonl,
    read_manifest,
    source_hash,
)
from dev.analysis.decisions import (
    CHANGES_CODE,
    DECISION_KINDS,
    REPORTS,
    LatestDecisions,
    current_decisions,
    pending_orphans,
    subject_states,
)


def plan_batches(
    orphans: Iterable[dict[str, Any]], *, batch_size: int
) -> list[list[dict[str, Any]]]:
    """Split orphans into batches of at most ``batch_size``, by folder.

    The orphans of one folder stay in one batch when they fit, and the next folders join that
    batch while it has room. Only a folder with more orphans than a batch holds is split.
    """

    def folder(row: Mapping[str, Any]) -> PurePosixPath:
        return PurePosixPath(row["file"]).parent

    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    ordered = sorted(orphans, key=lambda row: (folder(row), row["file"], row["start_line"]))
    for _, group in groupby(ordered, key=folder):
        rows = list(group)
        if len(current) + len(rows) > batch_size and current:
            batches.append(current)
            current = []
        if len(rows) > batch_size:
            batches.extend(
                rows[start : start + batch_size] for start in range(0, len(rows), batch_size)
            )
        else:
            current.extend(rows)
    if current:
        batches.append(current)
    return batches


def write_batches(
    root: Path, output: Path, log: Path, *, batch_size: int, source_lines: int
) -> list[Path]:
    """Write the review batches of the pending orphans.

    Args:
        root: Repository root, for the source of each orphan.
        output: Folder of the index and of ``orphans.jsonl``.
        log: The decisions log.
        batch_size: The most orphans in one batch.
        source_lines: The most source lines that one entry shows.

    Returns:
        The paths of the new batch files, in order.
    """

    commit = read_manifest(output)["commit"]
    symbol_rows, references = read_index(output)
    symbols = {row["symbol_id"]: row for row in symbol_rows}
    orphans = read_jsonl(output / "orphans.jsonl")
    batches = plan_batches(
        pending_orphans(orphans, symbols, current_decisions(log, output)),
        batch_size=batch_size,
    )
    folder = output / "review"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("orphans-*.md"):
        old.unlink()
    writer = _EntryWriter(root, symbols, references, source_lines)
    paths: list[Path] = []
    for number, batch in enumerate(batches, start=1):
        path = folder / f"orphans-{number:02d}.md"
        header = _header(number, len(batches), commit)
        path.write_text(header + "".join(writer.entry(row) for row in batch), encoding="utf-8")
        paths.append(path)
    return paths


def plan_duplicate_batches(
    groups: Iterable[dict[str, Any]], pending: Container[str], *, batch_size: int
) -> list[list[dict[str, Any]]]:
    """Pack the groups with a pending member into batches, in report order.

    A batch takes the next group while its pending members stay at most ``batch_size``. A
    group never splits, so a group with more pending members is a batch by itself. A group
    without a pending member is left out.
    """

    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    count = 0
    for group in groups:
        pending_count = sum(member["symbol_id"] in pending for member in group["members"])
        if not pending_count:
            continue
        if current and count + pending_count > batch_size:
            batches.append(current)
            current, count = [], 0
        current.append(group)
        count += pending_count
    if current:
        batches.append(current)
    return batches


def write_duplicate_batches(
    root: Path, output: Path, log: Path, *, batch_size: int, source_lines: int
) -> list[Path]:
    """Write the review batches of the duplicate groups with a pending member.

    Args:
        root: Repository root, for the source of each member.
        output: Folder of the index and of ``duplicates.jsonl``.
        log: The decisions log.
        batch_size: The most pending members in one batch, unless one group has more.
        source_lines: The most source lines that one entry shows.

    Returns:
        The paths of the new batch files, in order.
    """

    commit = read_manifest(output)["commit"]
    symbols = {row["symbol_id"]: row for row in read_jsonl(output / "symbols.jsonl")}
    decisions = current_decisions(log, output)
    states = subject_states("duplicates", output, decisions)
    pending = {subject for subject, state in states.items() if state != "settled"}
    batches = plan_duplicate_batches(
        read_jsonl(output / "duplicates.jsonl"), pending, batch_size=batch_size
    )
    folder = output / "review"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("duplicates-*.md"):
        old.unlink()
    writer = _GroupWriter(root, symbols, pending, decisions, source_lines)
    paths: list[Path] = []
    for number, batch in enumerate(batches, start=1):
        path = folder / f"duplicates-{number:02d}.md"
        header = _duplicate_header(number, len(batches), commit)
        path.write_text(
            header + "".join(writer.section(group) for group in batch), encoding="utf-8"
        )
        paths.append(path)
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Write the review batches with the settings, and print their paths.

    Returns:
        0 after the batches are written, or 2 when the index or the decisions log is not valid.
    """

    config, output, _ = parse_command(argv, __doc__.split("\n", 1)[0])
    settings = {"batch_size": config.batch_size, "source_lines": config.source_lines}
    log = ROOT / config.decisions_path
    try:
        paths = write_batches(ROOT, output, log, **settings)
        print(f"{len(paths)} orphan review batches in {output / 'review'}")
        if (output / "duplicates.jsonl").exists():
            duplicate_paths = write_duplicate_batches(ROOT, output, log, **settings)
            print(f"{len(duplicate_paths)} duplicate review batches in {output / 'review'}")
            paths += duplicate_paths
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for path in paths:
        print(path)
    return 0


class _EntryWriter:
    """Write the Markdown entry of an orphan from the index facts of all batches."""

    def __init__(
        self,
        root: Path,
        symbols: Mapping[str, Mapping[str, Any]],
        references: Iterable[Mapping[str, Any]],
        source_lines: int,
    ) -> None:
        self.root = root
        self.symbols = symbols
        self.source_lines = source_lines
        self.callers: dict[str, set[str]] = defaultdict(set)
        for reference in references:
            self.callers[reference["callee"]].add(reference["caller"])

    def entry(self, orphan: Mapping[str, Any]) -> str:
        """Return the Markdown entry of one orphan."""

        symbol_id = orphan["symbol_id"]
        symbol = self.symbols[symbol_id]
        lines, changed = _source_lines(self.root, symbol)
        docstring = symbol["docstring"].split("\n\n", 1)[0].replace("\n", " ") or "none"
        reason = orphan["reason"][:1].upper() + orphan["reason"][1:]
        facts = [
            f"- Category: {orphan['category']}, confidence {orphan['confidence']}. {reason}.",
            f"- Place: `{orphan['file']}` lines {orphan['start_line']} to "
            f"{orphan['end_line']}, {orphan['kind']}, {orphan['members']} members.",
            f"- Docstring: {docstring}",
            f"- Name mentions in other files: {orphan['mentions']}",
            f"- Test callers: {_names(self._test_callers(symbol_id))}",
            f"- Dead callers: {_names(orphan['dead_callers'])}",
        ]
        if symbol["signature"]:
            facts.insert(2, f"- Signature: `{symbol['signature']}`")
        if orphan["kind"] == "module":
            members = [
                row["name"] for row in self.symbols.values() if row["parent"] == symbol_id
            ]
            facts.append(f"- Members: {_names(members)}")
        if changed:
            facts.append(_CHANGED_NOTE)
        source = _source_block(symbol, lines, self.source_lines)
        command = (
            f"python3 -m dev.analysis.decisions record '{symbol_id}' "
            "--decision DECISION --reason 'EVIDENCE'"
        )
        return (
            f"\n### `{symbol_id}`\n\n"
            + "\n".join(facts)
            + f"\n\n{source}\n\nRecord: `{command}`\n"
        )

    def _test_callers(self, symbol_id: str) -> list[str]:
        """Return the test files whose code refers to a symbol or to a member of it."""

        prefix = (
            f"{symbol_id}:" if self.symbols[symbol_id]["kind"] == "module" else f"{symbol_id}."
        )
        files = {
            self.symbols[caller]["file"]
            for callee in [symbol_id, *(key for key in self.symbols if key.startswith(prefix))]
            for caller in self.callers.get(callee, ())
            if caller in self.symbols and self.symbols[caller]["test"]
        }
        return sorted(files)


class _GroupWriter:
    """Write the section of a duplicate group and the entries of its pending members."""

    def __init__(
        self,
        root: Path,
        symbols: Mapping[str, Mapping[str, Any]],
        pending: Container[str],
        decisions: LatestDecisions,
        source_lines: int,
    ) -> None:
        self.root = root
        self.symbols = symbols
        self.pending = pending
        self.decisions = decisions
        self.source_lines = source_lines

    def section(self, group: Mapping[str, Any]) -> str:
        """Return the section of one group: its members, its links, and the pending entries."""

        members = group["members"]
        rows = [
            "| Member | Same body as | Decision | Reason |",
            "| --- | --- | --- | --- |",
        ]
        for member in members:
            same = [
                other["symbol_id"]
                for other in members
                if other is not member and other["body_hash"] == member["body_hash"]
            ]
            row = self.decisions.get(("duplicates", member["symbol_id"]))
            reason = row["reason"].replace("|", "\\|") if row else ""
            rows.append(
                f"| `{member['symbol_id']}` | {_names(same)} | {self._decision(member, row)} "
                f"| {reason} |"
            )
        links = [
            f"- `{pair['left']}` and `{pair['right']}`: {pair['match']}, {pair['score']}"
            for pair in group["pairs"]
        ]
        entries = [
            self._entry(member) for member in members if member["symbol_id"] in self.pending
        ]
        return (
            f"\n## Group `{group['group_id']}`\n\n"
            f"A {group['kind']} group of {group['size']} members. "
            f"The weakest link scores {group['score']}.\n\n"
            + "\n".join(rows)
            + "\n\nLinks:\n\n"
            + "\n".join(links)
            + "\n"
            + "".join(entries)
        )

    def _decision(self, member: Mapping[str, Any], row: Mapping[str, Any] | None) -> str:
        """Return the latest decision of a member and its state, for the member table."""

        if row is None:
            return "pending"
        decision = f"{row['decision']} ({row['status']})"
        if member["symbol_id"] in self.pending:
            return f"changed after {decision}"
        return decision

    def _entry(self, member: Mapping[str, Any]) -> str:
        """Return the entry of one pending member, with its facts and its source."""

        symbol_id = member["symbol_id"]
        symbol = self.symbols[symbol_id]
        lines, changed = _source_lines(self.root, symbol)
        docstring = symbol["docstring"].split("\n\n", 1)[0].replace("\n", " ") or "none"
        facts = [
            f"- Place: `{member['file']}` lines {member['start_line']} to "
            f"{member['end_line']}, {member['tokens']} tokens.",
            f"- Signature: `{symbol['signature']}`",
            f"- Docstring: {docstring}",
            f"- Name mentions in other files: {symbol['mentions']}",
            f"- State: {'changed' if ('duplicates', symbol_id) in self.decisions else 'new'}",
        ]
        if changed:
            facts.append(_CHANGED_NOTE)
        command = (
            f"python3 -m dev.analysis.decisions record '{symbol_id}' --report duplicates "
            "--decision DECISION --reason 'EVIDENCE'"
        )
        source = _source_block(symbol, lines, self.source_lines)
        return (
            f"\n### `{symbol_id}`\n\n"
            + "\n".join(facts)
            + f"\n\n{source}\n\nRecord: `{command}`\n"
        )


_CHANGED_NOTE = (
    "- Note: the source changed after the index. Run "
    "`python3 -m dev.analysis.code_index` and the next commands again."
)


def _source_lines(root: Path, symbol: Mapping[str, Any]) -> tuple[list[str], bool]:
    """Return the current source lines of a symbol, and whether the index is older."""

    path = root / symbol["file"]
    try:
        code = python_code(symbol["file"], path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return [], True
    lines = code.splitlines()[symbol["start_line"] - 1 : symbol["end_line"]]
    return lines, source_hash(lines) != symbol["source_hash"]


def _source_block(symbol: Mapping[str, Any], lines: Sequence[str], limit: int) -> str:
    """Return at most ``limit`` source lines of a symbol in a code block of its language.

    A comment in that language after the lines counts the lines left out.
    """

    fence, comment = "python", "#"
    if symbol["language"] == "typescript":
        fence, comment = PurePosixPath(symbol["file"]).suffix.removeprefix("."), "//"
    elif symbol["language"] == "shell":
        fence = "bash"
    shown = lines[:limit]
    more = len(lines) - len(shown)
    note = f"\n{comment} ... {more} more lines" if more > 0 else ""
    return f"```{fence}\n" + "\n".join(shown) + f"{note}\n```"


def _duplicate_header(number: int, total: int, commit: str) -> str:
    """Return the instructions at the top of one duplicate batch file."""

    spec = REPORTS["duplicates"]
    kinds = "\n".join(f"- `{name}`: {meaning}" for name, meaning in spec.kinds.items())
    waiting = ", ".join(f"`{name}`" for name in spec.changes_code)
    return (
        f"# Duplicate review batch {number} of {total}\n\n"
        f"Index commit: `{commit}`.\n\n"
        "Decide each pending member below with one of these decisions:\n\n"
        f"{kinds}\n\n"
        "Read the whole group before you decide, and compare each member with the members it "
        "links to. A decision keys on the member, and it stays settled while the body of the "
        "member stays the same. Name the shared function in the reason of a `merge` decision. "
        "Each decision starts as `proposed`. A decision of the kinds "
        f"{waiting} waits for our approval before the code changes.\n"
    )


def _header(number: int, total: int, commit: str) -> str:
    """Return the instructions at the top of one batch file."""

    kinds = "\n".join(f"- `{name}`: {meaning}" for name, meaning in DECISION_KINDS.items())
    waiting = ", ".join(f"`{name}`" for name in CHANGES_CODE)
    return (
        f"# Orphan review batch {number} of {total}\n\n"
        f"Index commit: `{commit}`.\n\n"
        "Decide each orphan below with one of these decisions:\n\n"
        f"{kinds}\n\n"
        "Check the evidence before you decide. Use `git grep` for the name and `git log -S` "
        "for its history. Look at the jobs, CronJobs, and documents that can run it. Put the "
        "evidence in the reason. Each decision starts as `proposed`. A decision of the kinds "
        f"{waiting} waits for our approval before the code changes.\n"
    )


def _names(names: Sequence[str]) -> str:
    """Return names as a Markdown list in one line, or ``none``."""

    return ", ".join(f"`{name}`" for name in names) if names else "none"


if __name__ == "__main__":
    raise SystemExit(main())
