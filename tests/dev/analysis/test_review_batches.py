"""Check that review batches are small, keep related code together, and show the facts."""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from dev.analysis.records import read_jsonl, write_jsonl
from dev.analysis.settings import DEFAULT_CONFIG
from dev.analysis.decisions import record_decisions
from dev.analysis.review_batches import (
    main,
    plan_batches,
    write_batches,
    write_duplicate_batches,
)


def _batch_text(paths: list[Path]) -> str:
    """Return the text of all batch files."""

    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def test_batches_stay_small_and_never_split_a_folder_that_fits(analysis_output: Path) -> None:
    """Pack whole folders into batches, and split only a folder that is larger than a batch."""

    orphans = read_jsonl(analysis_output / "orphans.jsonl")

    batches = plan_batches(orphans, batch_size=3)

    assert sorted(row["symbol_id"] for batch in batches for row in batch) == sorted(
        row["symbol_id"] for row in orphans
    )
    assert all(1 <= len(batch) <= 3 for batch in batches)
    folders: dict[str, set[int]] = {}
    for number, batch in enumerate(batches):
        for row in batch:
            folders.setdefault(str(Path(row["file"]).parent), set()).add(number)
    sizes = {folder: 0 for folder in folders}
    for row in orphans:
        sizes[str(Path(row["file"]).parent)] += 1
    assert all(len(folders[folder]) == 1 for folder, size in sizes.items() if size <= 3)


def test_a_batch_entry_shows_the_facts_and_the_record_command(
    analysis_repo: Path, analysis_output: Path, tmp_path: Path
) -> None:
    """Show the category, the test callers, the dead callers, the source, and the command."""

    paths = write_batches(
        analysis_repo,
        analysis_output,
        tmp_path / "decisions.jsonl",
        batch_size=8,
        source_lines=40,
    )
    text = _batch_text(paths)

    assert all(path.parent == analysis_output / "review" for path in paths)
    assert "### `pkg.impl:only_tested`" in text
    assert "tests/test_impl.py" in text
    assert "def only_tested():" in text
    assert "`pkg.impl:dead_root`" in text
    assert "python3 -m dev.analysis.decisions record 'pkg.impl:only_tested' --decision" in text


def test_a_settled_orphan_leaves_the_batches_and_old_batches_go_away(
    analysis_repo: Path, analysis_output: Path, tmp_path: Path
) -> None:
    """Write only the pending orphans, and replace the batch files of an earlier run."""

    log = tmp_path / "decisions.jsonl"
    first = write_batches(analysis_repo, analysis_output, log, batch_size=1, source_lines=40)
    orphans = [row["symbol_id"] for row in read_jsonl(analysis_output / "orphans.jsonl")]
    record_decisions(
        log,
        analysis_output,
        orphans[1:],
        decision="keep",
        reason="Reviewed.",
        today=date(2026, 12, 20),
    )

    second = write_batches(analysis_repo, analysis_output, log, batch_size=1, source_lines=40)

    assert len(first) == len(orphans)
    assert len(second) == 1
    assert sorted((analysis_output / "review").glob("orphans-*.md")) == second
    assert f"### `{orphans[0]}`" in _batch_text(second)


def test_a_moved_orphan_keeps_its_decision_and_stays_out_of_the_batches(
    analysis_repo: Path,
    analysis_output: Path,
    tmp_path: Path,
    move_file: Callable[[str, str], None],
) -> None:
    """Write no batch for code that only moved after each of its orphans got a decision."""

    log = tmp_path / "decisions.jsonl"
    orphans = [row["symbol_id"] for row in read_jsonl(analysis_output / "orphans.jsonl")]
    record_decisions(
        log,
        analysis_output,
        orphans,
        decision="keep",
        reason="Reviewed.",
        today=date(2026, 12, 20),
    )
    move_file("pkg/unused_module.py", "pkg/attic.py")

    paths = write_batches(analysis_repo, analysis_output, log, batch_size=1, source_lines=40)

    assert "pkg.attic" in {
        row["symbol_id"] for row in read_jsonl(analysis_output / "orphans.jsonl")
    }
    assert paths == []


def test_an_entry_warns_when_the_source_changed_after_the_index(
    analysis_repo: Path, analysis_output: Path, tmp_path: Path
) -> None:
    """Tell the reviewer to index again when the file no longer matches the index."""

    impl = analysis_repo / "pkg" / "impl.py"
    impl.write_text(impl.read_text().replace("return 2", "return 3"))

    text = _batch_text(
        write_batches(
            analysis_repo,
            analysis_output,
            tmp_path / "decisions.jsonl",
            batch_size=50,
            source_lines=40,
        )
    )

    entry = text.split("### `pkg.impl:only_tested`", 1)[1].split("### ", 1)[0]
    assert "changed after the index" in entry


def test_a_folder_stays_whole_when_a_subfolder_sorts_between_its_files() -> None:
    """Group by folder before the path order, so ``dev/analysis/`` cannot split ``dev/``."""

    orphans = [
        {"symbol_id": name, "file": file, "start_line": 1}
        for name, file in [("a", "dev/a.py"), ("x", "dev/analysis/x.py"), ("b", "dev/b.py")]
    ]

    batches = plan_batches(orphans, batch_size=2)

    assert [[row["symbol_id"] for row in batch] for batch in batches] == [["a", "b"], ["x"]]


@pytest.fixture
def duplicate_output(analysis_output: Path) -> Path:
    """Add three duplicate groups of real index symbols to the example output folder."""

    symbols = {row["symbol_id"]: row for row in read_jsonl(analysis_output / "symbols.jsonl")}

    def member(symbol_id: str, body_hash: str) -> dict[str, Any]:
        row = symbols[symbol_id]
        return {
            "symbol_id": symbol_id,
            "file": row["file"],
            "start_line": row["start_line"],
            "end_line": row["end_line"],
            "body_hash": body_hash,
            "tokens": 40,
        }

    def group(group_id: str, ids: list[str], pairs: list[tuple[int, int, float, str]]) -> dict:
        return {
            "group_id": group_id,
            "kind": "similar",
            "size": len(ids),
            "score": min(pair[2] for pair in pairs),
            "members": [member(symbol_id, f"h-{symbol_id}") for symbol_id in ids],
            "pairs": [
                {"left": ids[left], "right": ids[right], "score": score, "match": match}
                for left, right, score, match in pairs
            ],
        }

    write_jsonl(
        analysis_output / "duplicates.jsonl",
        [
            group(
                "dup-000000000003",
                ["pkg.tools.runner:go", "pkg.jobs.runner:go", "pkg.impl:helper"],
                [(0, 1, 0.95, "same-name"), (1, 2, 0.8, "cross-name")],
            ),
            group(
                "dup-000000000001",
                ["pkg.impl:dead_root", "pkg.impl:dead_leaf"],
                [(0, 1, 0.9, "cross-name")],
            ),
            group(
                "dup-000000000002",
                ["pkg.job:handler", "pkg.job:unused_job"],
                [(0, 1, 0.85, "cross-name")],
            ),
        ],
    )
    return analysis_output


def _keep(log: Path, output: Path, subjects: list[str]) -> None:
    """Record a duplicate ``keep`` decision for the subjects."""

    record_decisions(
        log,
        output,
        subjects,
        decision="keep",
        reason="Kept for the tool.",
        today=date(2026, 12, 20),
        report="duplicates",
    )


def test_a_duplicate_entry_shows_the_whole_group_and_the_decisions_of_its_members(
    analysis_repo: Path, duplicate_output: Path, tmp_path: Path
) -> None:
    """Show each member with its decision and each link, and an entry for a pending member."""

    log = tmp_path / "decisions.jsonl"
    _keep(log, duplicate_output, ["pkg.impl:dead_leaf"])

    paths = write_duplicate_batches(
        analysis_repo, duplicate_output, log, batch_size=8, source_lines=40
    )
    text = _batch_text(paths)

    assert all(path.name.startswith("duplicates-") for path in paths)
    group = text.split("## Group `dup-000000000001`", 1)[1].split("## Group", 1)[0]
    assert "| `pkg.impl:dead_leaf` | none | keep (proposed) | Kept for the tool. |" in group
    assert "`pkg.impl:dead_root` and `pkg.impl:dead_leaf`: cross-name, 0.9" in group
    assert "### `pkg.impl:dead_root`" in group
    assert "def dead_root():" in group
    assert "### `pkg.impl:dead_leaf`" not in group
    assert (
        "python3 -m dev.analysis.decisions record 'pkg.impl:dead_root' --report duplicates "
        "--decision" in group
    )


def test_duplicate_batches_keep_each_group_whole_and_leave_out_settled_groups(
    analysis_repo: Path, duplicate_output: Path, tmp_path: Path
) -> None:
    """Never split a group, drop a group with no pending member, and replace old batches."""

    log = tmp_path / "decisions.jsonl"
    _keep(log, duplicate_output, ["pkg.job:handler", "pkg.job:unused_job"])
    orphan_batches = write_batches(
        analysis_repo, duplicate_output, log, batch_size=8, source_lines=40
    )
    stale = duplicate_output / "review" / "duplicates-09.md"
    stale.write_text("old", encoding="utf-8")

    paths = write_duplicate_batches(
        analysis_repo, duplicate_output, log, batch_size=2, source_lines=40
    )

    texts = [path.read_text(encoding="utf-8") for path in paths]
    assert len(paths) == 2
    assert texts[0].count("\n### `") == 3 and "## Group `dup-000000000003`" in texts[0]
    assert "## Group `dup-000000000001`" in texts[1]
    assert "dup-000000000002" not in "".join(texts)
    assert not stale.exists()
    assert all(path.exists() for path in orphan_batches)


def test_a_member_whose_body_changed_after_its_decision_is_pending_again(
    analysis_repo: Path, duplicate_output: Path, tmp_path: Path
) -> None:
    """Show the old decision with its reason, and an entry, when the body changed."""

    log = tmp_path / "decisions.jsonl"
    _keep(log, duplicate_output, ["pkg.impl:dead_leaf"])
    groups = read_jsonl(duplicate_output / "duplicates.jsonl")
    for group in groups:
        for member in group["members"]:
            if member["symbol_id"] == "pkg.impl:dead_leaf":
                member["body_hash"] = "changed"
    write_jsonl(duplicate_output / "duplicates.jsonl", groups)

    text = _batch_text(
        write_duplicate_batches(
            analysis_repo, duplicate_output, log, batch_size=8, source_lines=40
        )
    )

    group = text.split("## Group `dup-000000000001`", 1)[1].split("## Group", 1)[0]
    assert "| changed after keep (proposed) | Kept for the tool. |" in group
    assert "### `pkg.impl:dead_leaf`" in group
    assert "- State: changed" in group


def test_a_bad_log_line_stops_the_batches_with_its_line_number(
    analysis_output: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit 2 with the file and line of a bad decision, and write no batch."""

    log = tmp_path / "decisions.jsonl"
    log.write_text('{"report": "orphans"}\n', encoding="utf-8")
    config = tmp_path / "analysis.toml"
    config.write_text(
        DEFAULT_CONFIG.read_text().replace(
            'decisions = "dev/analysis/decisions.jsonl"', f'decisions = "{log}"'
        )
    )

    code = main(["--config", str(config), "--output", str(analysis_output)])

    assert code == 2
    assert "decisions.jsonl:1: no subject" in capsys.readouterr().err
    assert not (analysis_output / "review").exists()
