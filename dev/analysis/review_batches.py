"""Write small review batches of the orphans that no decision settles.

Run ``python3 -m dev.analysis.review_batches`` after ``python3 -m dev.analysis.orphans``. The
command replaces the files ``review/orphans-*.md`` in the output folder. A batch holds at most
``batch_size`` orphans and keeps the orphans of one folder together, so a reviewer can judge
related code at the same time. Each entry shows the facts of the orphan, the test files that
reach it, and its source. It ends with the command that records a decision with
``python3 -m dev.analysis.decisions``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import groupby
from pathlib import Path, PurePosixPath
from typing import Any

from dev.analysis.code_index import (
    ROOT,
    parse_command,
    python_code,
    read_index,
    read_jsonl,
    read_manifest,
    source_hash,
)
from dev.analysis.decisions import (
    CHANGES_CODE,
    DECISION_KINDS,
    load_decisions,
    pending_orphans,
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
        pending_orphans(orphans, symbols, load_decisions(log)), batch_size=batch_size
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


def main(argv: Sequence[str] | None = None) -> int:
    """Write the review batches with the settings, and print their paths.

    Returns:
        0 after the batches are written.
    """

    config, output, _ = parse_command(argv, __doc__.split("\n", 1)[0])
    paths = write_batches(
        ROOT,
        output,
        ROOT / config.decisions_path,
        batch_size=config.batch_size,
        source_lines=config.source_lines,
    )
    print(f"{len(paths)} review batches in {output / 'review'}")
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
        lines, changed = self._source(symbol)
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
            facts.append(
                "- Note: the source changed after the index. Run "
                "`python3 -m dev.analysis.code_index` and the next commands again."
            )
        shown = lines[: self.source_lines]
        more = len(lines) - len(shown)
        source = "\n".join(shown) + (f"\n# ... {more} more lines" if more > 0 else "")
        command = (
            f"python3 -m dev.analysis.decisions record '{symbol_id}' "
            "--decision DECISION --reason 'EVIDENCE'"
        )
        return (
            f"\n### `{symbol_id}`\n\n"
            + "\n".join(facts)
            + f"\n\n```python\n{source}\n```\n\nRecord: `{command}`\n"
        )

    def _source(self, symbol: Mapping[str, Any]) -> tuple[list[str], bool]:
        """Return the current source lines of a symbol, and whether the index is older."""

        path = self.root / symbol["file"]
        try:
            code = python_code(symbol["file"], path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return [], True
        lines = code.splitlines()[symbol["start_line"] - 1 : symbol["end_line"]]
        return lines, source_hash(lines) != symbol["source_hash"]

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
