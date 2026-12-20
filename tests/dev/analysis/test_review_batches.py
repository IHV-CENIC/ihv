"""Check that review batches are small, keep a folder together, and show the facts."""

from datetime import date
from pathlib import Path

from dev.analysis.code_index import read_jsonl
from dev.analysis.decisions import record_decisions
from dev.analysis.review_batches import plan_batches, write_batches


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
