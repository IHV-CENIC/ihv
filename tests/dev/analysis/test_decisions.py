"""Check that a decision settles its subject until a fact of the review changes."""

from collections.abc import Callable
from datetime import date
import json
from pathlib import Path
from typing import Any

import pytest

from dev.analysis.code_index import build_index, write_index
from dev.analysis.records import read_index, read_jsonl, write_jsonl
from dev.analysis.settings import DEFAULT_CONFIG, load_config
from dev.analysis.decisions import (
    approve_decisions,
    current_decisions,
    load_decisions,
    main,
    pending_orphans,
    record_decisions,
    subject_states,
    summary_text,
)
from dev.analysis.orphans import find_orphans

TODAY = date(2026, 12, 20)


def _symbols(output: Path) -> dict[str, dict[str, object]]:
    """Return the symbol records of the index by symbol ID."""

    return {row["symbol_id"]: row for row in read_index(output)[0]}


def _record(log: Path, output: Path, subjects: list[str], decision: str, reason: str) -> list:
    """Record one decision for the subjects on the test date."""

    return record_decisions(
        log, output, subjects, decision=decision, reason=reason, today=TODAY
    )


def _change_code_hash(output: Path, symbol_id: str) -> None:
    """Rewrite the index so that one symbol has another code hash."""

    rows = read_jsonl(output / "symbols.jsonl")
    for row in rows:
        if row["symbol_id"] == symbol_id:
            row["code_hash"] = "changed"
    write_jsonl(output / "symbols.jsonl", rows)


def test_a_recorded_decision_keeps_the_facts_of_the_review(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Store the category, code hash, and index commit with the decision and its reason."""

    log = tmp_path / "decisions.jsonl"

    [row] = _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")

    assert row == {
        "report": "orphans",
        "subject": "pkg.impl:dead_root",
        "category": "unreachable",
        "code_hash": _symbols(analysis_output)["pkg.impl:dead_root"]["code_hash"],
        "commit": "fixture-commit",
        "decision": "remove",
        "status": "proposed",
        "reason": "No caller.",
        "date": "2026-12-20",
    }
    assert load_decisions(log) == {("orphans", "pkg.impl:dead_root"): row}


@pytest.mark.parametrize(
    ("subject", "decision", "reason", "message"),
    [
        ("pkg.impl:exported", "remove", "Live.", "not a current orphan"),
        ("pkg.impl:dead_root", "delete", "Unknown decision.", "unknown decision"),
        ("pkg.impl:dead_root", "keep", " ", "needs a reason"),
    ],
)
def test_a_decision_needs_a_current_orphan_a_known_decision_and_a_reason(
    analysis_output: Path,
    tmp_path: Path,
    subject: str,
    decision: str,
    reason: str,
    message: str,
) -> None:
    """Refuse a live symbol, an unknown decision, and an empty reason, and write nothing."""

    log = tmp_path / "decisions.jsonl"

    with pytest.raises(ValueError, match=message):
        _record(log, analysis_output, [subject], decision, reason)
    assert not log.exists()


def test_a_decision_needs_an_orphan_report_of_the_current_index(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Refuse an orphan that the index no longer holds, because the report is older."""

    rows = read_jsonl(analysis_output / "symbols.jsonl")
    write_jsonl(
        analysis_output / "symbols.jsonl",
        [row for row in rows if row["symbol_id"] != "pkg.impl:dead_root"],
    )

    with pytest.raises(ValueError, match="orphans again"):
        _record(
            tmp_path / "decisions.jsonl", analysis_output, ["pkg.impl:dead_root"], "keep", "x"
        )


def test_a_settled_orphan_is_pending_again_when_its_code_or_category_changes(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Leave a decided orphan out of the review until a fact that the decision used changes."""

    log = tmp_path / "decisions.jsonl"
    subjects = ["pkg.impl:dead_root", "pkg.impl:only_tested"]
    _record(log, analysis_output, subjects, "keep", "Manual tool.")
    orphans = read_jsonl(analysis_output / "orphans.jsonl")
    symbols = _symbols(analysis_output)

    def pending() -> set[str]:
        return {
            row["symbol_id"] for row in pending_orphans(orphans, symbols, load_decisions(log))
        }

    assert set(subjects).isdisjoint(pending())
    assert "pkg.impl:dead_leaf" in pending()

    symbols["pkg.impl:dead_root"] = {**symbols["pkg.impl:dead_root"], "code_hash": "changed"}
    for orphan in orphans:
        if orphan["symbol_id"] == "pkg.impl:only_tested":
            orphan["category"] = "unreachable"
    assert set(subjects) <= pending()


def test_a_docstring_or_format_change_leaves_a_settled_orphan_settled(
    analysis_repo: Path, analysis_output: Path, tmp_path: Path
) -> None:
    """Keep a decision when a later edit changes only the docstring, comments, or format."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "keep", "Manual tool.")
    lines_before = _symbols(analysis_output)["pkg.impl:dead_root"]["source_hash"]
    impl = analysis_repo / "pkg" / "impl.py"
    impl.write_text(
        impl.read_text().replace(
            "def dead_root():\n    return dead_leaf()\n",
            'def dead_root():\n    """Start the leaf."""\n\n'
            "    # By hand.\n    return (dead_leaf())\n",
        )
    )
    config = load_config()
    index = build_index(analysis_repo, config)
    write_index(index, analysis_output, commit="later-commit")
    orphans = find_orphans(index.symbols, index.references, config)

    symbols = _symbols(analysis_output)
    pending = pending_orphans(orphans, symbols, load_decisions(log))

    assert symbols["pkg.impl:dead_root"]["source_hash"] != lines_before
    assert "pkg.impl:dead_root" not in {row["symbol_id"] for row in pending}


def test_a_moved_orphan_keeps_its_decision(
    analysis_output: Path, tmp_path: Path, move_file: Callable[[str, str], None]
) -> None:
    """Carry a decision to the new symbol ID when the code moves to another file."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.unused_module"], "remove", "No caller.")
    move_file("pkg/unused_module.py", "pkg/attic.py")

    decisions = current_decisions(log, analysis_output)

    assert subject_states("orphans", analysis_output, decisions)["pkg.attic"] == "settled"
    carried = decisions[("orphans", "pkg.attic")]
    assert (carried["decision"], carried["carried_from"]) == (
        "remove",
        "pkg.unused_module",
    )


def test_the_summary_counts_moved_code_as_carried_over_and_not_closed(
    analysis_output: Path, tmp_path: Path, move_file: Callable[[str, str], None]
) -> None:
    """Count each current subject with a carried decision once, also after a second move."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.unused_module"], "remove", "No caller.")
    move_file("pkg/unused_module.py", "pkg/attic.py")
    approve_decisions(log, analysis_output, ["pkg.attic"], today=TODAY)
    move_file("pkg/attic.py", "pkg/archive.py")

    decisions = current_decisions(log, analysis_output)
    text = summary_text(analysis_output, decisions)

    assert decisions[("orphans", "pkg.archive")]["carried_from"] == "pkg.attic"
    assert "- Closed: 0" in text
    assert "- Carried over after a move: 1" in text


def test_a_moved_orphan_needs_a_review_when_its_category_changed(
    analysis_output: Path, tmp_path: Path, move_file: Callable[[str, str], None]
) -> None:
    """Keep the facts of the old decision, so a fact that the move changed shows."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.unused_module"], "keep", "Manual tool.")
    move_file("pkg/unused_module.py", "pkg/attic.py")
    rows = read_jsonl(analysis_output / "orphans.jsonl")
    for row in rows:
        if row["symbol_id"] == "pkg.attic":
            row["category"] = "test-only"
    write_jsonl(analysis_output / "orphans.jsonl", rows)

    decisions = current_decisions(log, analysis_output)

    assert subject_states("orphans", analysis_output, decisions)["pkg.attic"] == "changed"


def test_an_approved_removal_carries_over_without_its_approval(
    analysis_output: Path, tmp_path: Path, move_file: Callable[[str, str], None]
) -> None:
    """Ask for our approval again, because the same code can come back after a removal."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.unused_module"], "remove", "No caller.")
    approve_decisions(log, analysis_output, ["pkg.unused_module"], today=TODAY)
    move_file("pkg/unused_module.py", "pkg/attic.py")

    carried = current_decisions(log, analysis_output)[("orphans", "pkg.attic")]

    assert (carried["decision"], carried["status"]) == ("remove", "proposed")


def test_approval_of_a_moved_subject_records_its_new_symbol_id(
    analysis_output: Path, tmp_path: Path, move_file: Callable[[str, str], None]
) -> None:
    """Write the approval under the new symbol ID, with the ID that the decision came from."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.unused_module"], "remove", "No caller.")
    move_file("pkg/unused_module.py", "pkg/attic.py")

    approve_decisions(log, analysis_output, ["pkg.attic"], today=TODAY)

    row = read_jsonl(log)[-1]
    assert (row["subject"], row["status"]) == ("pkg.attic", "approved")
    assert row["carried_from"] == "pkg.unused_module"


VALID_LINE = {
    "report": "orphans",
    "subject": "pkg.impl:dead_root",
    "category": "unreachable",
    "code_hash": "0123456789abcdef",
    "commit": "fixture-commit",
    "decision": "keep",
    "status": "proposed",
    "reason": "Manual tool.",
    "date": "2026-12-20",
}


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("{not json", "not a JSON object"),
        ('["keep"]', "not a JSON object"),
        (json.dumps({**VALID_LINE, "report": "lint"}), "unknown report 'lint'"),
        (json.dumps({k: v for k, v in VALID_LINE.items() if k != "reason"}), "no reason"),
        (
            json.dumps({k: v for k, v in VALID_LINE.items() if k != "code_hash"}),
            "no code_hash",
        ),
        (json.dumps({**VALID_LINE, "decision": "merge"}), "unknown decision 'merge'"),
        (json.dumps({**VALID_LINE, "status": "done"}), "unknown status 'done'"),
        (json.dumps({**VALID_LINE, "subject": ["pkg.impl:dead_root"]}), "subject is not text"),
        (json.dumps({**VALID_LINE, "report": ["orphans"]}), "report is not text"),
    ],
)
def test_reading_the_log_names_the_line_of_a_bad_record(
    tmp_path: Path, line: str, message: str
) -> None:
    """Stop with the file, the line number, and the fault, instead of a later KeyError."""

    log = tmp_path / "decisions.jsonl"
    log.write_text(json.dumps(VALID_LINE) + "\n\n" + line + "\n")

    with pytest.raises(ValueError, match=rf"decisions\.jsonl:3: .*{message}"):
        load_decisions(log)


def test_a_bad_log_line_stops_each_decisions_command_with_exit_code_2(
    analysis_output: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Print the file and line of a bad decision, instead of a traceback."""

    log = tmp_path / "decisions.jsonl"
    log.write_text(json.dumps({**VALID_LINE, "status": "done"}) + "\n", encoding="utf-8")
    options = ["--config", str(_config(tmp_path, log)), "--output", str(analysis_output)]

    for command in (["summary"], ["approve", "pkg.impl:dead_root"]):
        assert main([*options, *command]) == 2
        assert "decisions.jsonl:1: unknown status 'done'" in capsys.readouterr().err


def test_approval_appends_a_record_and_keeps_the_history(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Add an approved copy of the proposal, and keep the proposal as history."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")

    approve_decisions(log, analysis_output, ["pkg.impl:dead_root"], today=date(2026, 12, 21))

    assert [row["status"] for row in read_jsonl(log)] == ["proposed", "approved"]
    assert load_decisions(log)[("orphans", "pkg.impl:dead_root")]["date"] == "2026-12-21"


def test_approval_needs_a_decision_about_the_current_code(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Refuse to approve a missing decision, or one whose code changed after the review."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")
    _change_code_hash(analysis_output, "pkg.impl:dead_root")

    with pytest.raises(ValueError, match="no decision"):
        approve_decisions(log, analysis_output, ["pkg.impl:dead_leaf"], today=TODAY)
    with pytest.raises(ValueError, match="review it again"):
        approve_decisions(log, analysis_output, ["pkg.impl:dead_root"], today=TODAY)
    assert len(read_jsonl(log)) == 1


def _close(output: Path, *symbol_ids: str) -> None:
    """Remove orphans from the report, as a change of the code does."""

    rows = read_jsonl(output / "orphans.jsonl")
    kept = [row for row in rows if row["symbol_id"] not in symbol_ids]
    write_jsonl(output / "orphans.jsonl", kept)


def _config(tmp_path: Path, log: Path) -> Path:
    """Write a copy of the default configuration that keeps the decisions in ``log``."""

    text = DEFAULT_CONFIG.read_text().replace(
        'decisions = "dev/analysis/decisions.jsonl"', f'decisions = "{log}"'
    )
    assert f'decisions = "{log}"' in text, "the test must not write to the real log"
    config = tmp_path / "analysis.toml"
    config.write_text(text)
    return config


def test_approval_of_a_closed_subject_needs_the_closed_option(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Refuse a closed subject without ``closed``, and approve it with ``closed``."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")
    _close(analysis_output, "pkg.impl:dead_root")

    with pytest.raises(ValueError, match="left the report: pkg.impl:dead_root; use --closed"):
        approve_decisions(log, analysis_output, ["pkg.impl:dead_root"], today=TODAY)
    approve_decisions(log, analysis_output, ["pkg.impl:dead_root"], today=TODAY, closed=True)

    assert [row["status"] for row in read_jsonl(log)] == ["proposed", "approved"]


def test_the_closed_option_refuses_a_subject_in_the_report(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Approve a current subject only after a check of its facts, so never with ``closed``."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_leaf"], "remove", "No caller.")

    with pytest.raises(ValueError, match="still in the report: pkg.impl:dead_leaf; approve"):
        approve_decisions(
            log, analysis_output, ["pkg.impl:dead_leaf"], today=TODAY, closed=True
        )
    assert len(read_jsonl(log)) == 1


@pytest.mark.parametrize(
    ("decision", "approved"), [("keep", False), ("remove", True)], ids=["keep", "approved"]
)
def test_the_closed_option_takes_only_a_code_change_that_waits_for_approval(
    analysis_output: Path, tmp_path: Path, decision: str, approved: bool
) -> None:
    """Refuse a closed decision that changes no code, or that the log already approves."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], decision, "Reviewed.")
    if approved:
        approve_decisions(log, analysis_output, ["pkg.impl:dead_root"], today=TODAY)
    _close(analysis_output, "pkg.impl:dead_root")
    before = read_jsonl(log)

    with pytest.raises(ValueError, match="waits for approval, not pkg.impl:dead_root"):
        approve_decisions(
            log, analysis_output, ["pkg.impl:dead_root"], today=TODAY, closed=True
        )
    assert read_jsonl(log) == before


def test_the_approve_command_takes_the_closed_option(
    analysis_output: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pass ``--closed`` from the command line to the approval."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")
    _close(analysis_output, "pkg.impl:dead_root")
    options = ["--config", str(_config(tmp_path, log)), "--output", str(analysis_output)]

    assert main([*options, "approve", "--closed", "pkg.impl:dead_root"]) == 0
    assert "approved 1 decisions" in capsys.readouterr().out
    assert [row["status"] for row in read_jsonl(log)] == ["proposed", "approved"]


def test_the_summary_counts_a_closed_code_change_without_our_approval(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Count a closed subject whose code change still waits for approval, and nothing else."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")
    _record(log, analysis_output, ["pkg.job:unused_job"], "remove", "Old job.")
    _record(log, analysis_output, ["pkg.impl:dead_leaf"], "keep", "Manual tool.")
    approve_decisions(log, analysis_output, ["pkg.job:unused_job"], today=TODAY)
    _close(analysis_output, "pkg.impl:dead_root", "pkg.job:unused_job", "pkg.impl:dead_leaf")

    text = summary_text(analysis_output, load_decisions(log))

    assert "Closed: 3" in text
    assert "Closed without our approval: 1" in text


def test_the_summary_groups_decisions_and_counts_each_state(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Count pending, changed, closed, and waiting decisions, and show each reason."""

    log = tmp_path / "decisions.jsonl"
    _record(log, analysis_output, ["pkg.impl:dead_root"], "remove", "No caller.")
    _record(log, analysis_output, ["pkg.impl:dead_leaf"], "keep", "Manual tool.")
    _record(log, analysis_output, ["pkg.job:unused_job"], "remove", "Old job.")
    approve_decisions(log, analysis_output, ["pkg.impl:dead_leaf"], today=TODAY)
    orphans = [
        row
        for row in read_jsonl(analysis_output / "orphans.jsonl")
        if row["symbol_id"] != "pkg.impl:dead_leaf"
    ]
    write_jsonl(analysis_output / "orphans.jsonl", orphans)
    _change_code_hash(analysis_output, "pkg.impl:dead_root")

    text = summary_text(analysis_output, load_decisions(log))

    assert f"Pending: {len(orphans) - 1}" in text
    assert "Changed since the decision: 1" in text
    assert "Closed: 1" in text
    assert "Waiting for our approval: 1" in text
    assert "`pkg.impl:dead_root`" in text and "No caller." in text
    assert "`pkg.impl:dead_leaf`" in text
    assert json.loads(log.read_text().splitlines()[-1])["status"] == "approved"


def _member(symbol_id: str, body_hash: str) -> dict[str, Any]:
    """Return one member record of ``duplicates.jsonl``."""

    file = symbol_id.split(":")[0].replace(".", "/") + ".py"
    return {
        "symbol_id": symbol_id,
        "file": file,
        "start_line": 1,
        "end_line": 4,
        "body_hash": body_hash,
        "tokens": 40,
    }


def _write_groups(output: Path, *groups: tuple[str, list[dict[str, Any]]]) -> None:
    """Write one ``duplicates.jsonl`` record for each group ID and its members."""

    write_jsonl(
        output / "duplicates.jsonl",
        [
            {
                "group_id": group_id,
                "kind": "similar",
                "size": len(members),
                "score": 0.9,
                "members": members,
                "pairs": [],
            }
            for group_id, members in groups
        ],
    )


@pytest.fixture
def duplicate_output(analysis_output: Path) -> Path:
    """Add one group of two near copies to the output folder of the example index."""

    _write_groups(
        analysis_output,
        ("dup-000000000001", [_member("pkg.a:digest", "h1"), _member("pkg.b:sha", "h2")]),
    )
    return analysis_output


def _record_duplicate(log: Path, output: Path, subjects: list[str], decision: str) -> list:
    """Record one duplicate decision for the subjects on the test date."""

    return record_decisions(
        log,
        output,
        subjects,
        decision=decision,
        reason="Use common.io.file_hashes.sha256_file.",
        today=TODAY,
        report="duplicates",
    )


def test_a_duplicate_decision_keys_on_the_member_and_keeps_its_body_hash(
    duplicate_output: Path, tmp_path: Path
) -> None:
    """Store the member symbol ID and its body hash, not the group ID."""

    log = tmp_path / "decisions.jsonl"

    [row] = _record_duplicate(log, duplicate_output, ["pkg.a:digest"], "merge")

    assert row == {
        "report": "duplicates",
        "subject": "pkg.a:digest",
        "body_hash": "h1",
        "commit": "fixture-commit",
        "decision": "merge",
        "status": "proposed",
        "reason": "Use common.io.file_hashes.sha256_file.",
        "date": "2026-12-20",
    }
    assert load_decisions(log) == {("duplicates", "pkg.a:digest"): row}


@pytest.mark.parametrize(
    ("subject", "decision", "message"),
    [
        ("pkg.impl:dead_root", "keep", "not a current duplicate member"),
        ("pkg.a:digest", "remove", "unknown decision"),
    ],
)
def test_a_duplicate_decision_needs_a_current_member_and_a_duplicate_kind(
    duplicate_output: Path, tmp_path: Path, subject: str, decision: str, message: str
) -> None:
    """Refuse a symbol outside the groups and an orphan decision kind, and write nothing."""

    log = tmp_path / "decisions.jsonl"

    with pytest.raises(ValueError, match=message):
        _record_duplicate(log, duplicate_output, [subject], decision)
    assert not log.exists()


def test_a_moved_duplicate_member_keeps_its_decision(
    duplicate_output: Path, tmp_path: Path
) -> None:
    """Carry a duplicate decision to the member with the same body hash and a new ID."""

    log = tmp_path / "decisions.jsonl"
    _record_duplicate(log, duplicate_output, ["pkg.a:digest"], "merge")
    _write_groups(
        duplicate_output,
        ("dup-000000000002", [_member("pkg.c:digest", "h1"), _member("pkg.b:sha", "h2")]),
    )

    decisions = current_decisions(log, duplicate_output)

    assert (
        subject_states("duplicates", duplicate_output, decisions)["pkg.c:digest"] == "settled"
    )
    assert decisions[("duplicates", "pkg.c:digest")]["carried_from"] == "pkg.a:digest"


def test_a_moved_member_keeps_its_decision_beside_a_twin_with_its_own_decision(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Match the moved member among the members without a decision, not among all members."""

    log = tmp_path / "decisions.jsonl"
    twin = _member("pkg.s:twin", "h1")
    _write_groups(analysis_output, ("dup-1", [_member("pkg.a:digest", "h1"), twin]))
    _record_duplicate(log, analysis_output, ["pkg.a:digest", "pkg.s:twin"], "keep")
    _write_groups(analysis_output, ("dup-2", [_member("pkg.c:digest", "h1"), twin]))

    decisions = current_decisions(log, analysis_output)

    assert (
        subject_states("duplicates", analysis_output, decisions)["pkg.c:digest"] == "settled"
    )


def test_a_decision_stays_with_code_that_left_the_report_but_not_the_index(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Carry nothing from a subject that the index still holds, so its code did not move."""

    log = tmp_path / "decisions.jsonl"
    other = _member("pkg.b:sha", "h2")
    _write_groups(analysis_output, ("dup-1", [_member("pkg.impl:dead_root", "h1"), other]))
    _record_duplicate(log, analysis_output, ["pkg.impl:dead_root"], "merge")
    _write_groups(analysis_output, ("dup-2", [_member("pkg.c:digest", "h1"), other]))

    decisions = current_decisions(log, analysis_output)

    assert subject_states("duplicates", analysis_output, decisions)["pkg.c:digest"] == "new"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ([("pkg.a:digest", "h1")], [("pkg.c:digest", "h1"), ("pkg.d:digest", "h1")]),
        ([("pkg.a:digest", "h1"), ("pkg.b:sha", "h1")], [("pkg.c:digest", "h1")]),
    ],
    ids=["two new copies", "two old decisions"],
)
def test_a_decision_carries_over_only_to_a_unique_match(
    analysis_output: Path,
    tmp_path: Path,
    before: list[tuple[str, str]],
    after: list[tuple[str, str]],
) -> None:
    """Leave a new member pending when its body hash matches more than one subject."""

    log = tmp_path / "decisions.jsonl"
    other = _member("pkg.e:other", "h9")
    _write_groups(analysis_output, ("dup-1", [*(_member(*m) for m in before), other]))
    _record_duplicate(log, analysis_output, [subject for subject, _ in before], "keep")
    _write_groups(analysis_output, ("dup-2", [*(_member(*m) for m in after), other]))

    decisions = current_decisions(log, analysis_output)

    states = subject_states("duplicates", analysis_output, decisions)
    assert {states[subject] for subject, _ in after} == {"new"}


def test_a_new_member_leaves_a_settled_member_settled_until_its_body_changes(
    duplicate_output: Path, tmp_path: Path
) -> None:
    """Review only the new copy when a group grows, and the old copy again when it changes."""

    log = tmp_path / "decisions.jsonl"
    _record_duplicate(log, duplicate_output, ["pkg.a:digest", "pkg.b:sha"], "keep")
    _write_groups(
        duplicate_output,
        (
            "dup-000000000002",
            [
                _member("pkg.a:digest", "h1"),
                _member("pkg.b:sha", "h2-changed"),
                _member("pkg.c:checksum", "h3"),
            ],
        ),
    )

    states = subject_states("duplicates", duplicate_output, load_decisions(log))

    assert states == {
        "pkg.a:digest": "settled",
        "pkg.b:sha": "changed",
        "pkg.c:checksum": "new",
    }


def test_approval_needs_a_duplicate_decision_about_the_current_body(
    duplicate_output: Path, tmp_path: Path
) -> None:
    """Approve a current merge, and refuse one whose body changed after the review."""

    log = tmp_path / "decisions.jsonl"
    _record_duplicate(log, duplicate_output, ["pkg.a:digest", "pkg.b:sha"], "merge")
    approve_decisions(
        log, duplicate_output, ["pkg.a:digest"], today=TODAY, report="duplicates"
    )
    _write_groups(
        duplicate_output,
        ("dup-000000000001", [_member("pkg.a:digest", "h1"), _member("pkg.b:sha", "h9")]),
    )

    with pytest.raises(ValueError, match="review it again"):
        approve_decisions(
            log, duplicate_output, ["pkg.b:sha"], today=TODAY, report="duplicates"
        )
    assert [row["status"] for row in read_jsonl(log)] == ["proposed", "proposed", "approved"]


def test_the_summary_has_a_section_for_each_report_with_its_counts(
    duplicate_output: Path, tmp_path: Path
) -> None:
    """Count the duplicate members apart from the orphans, with the waiting merges."""

    log = tmp_path / "decisions.jsonl"
    _record_duplicate(log, duplicate_output, ["pkg.a:digest"], "merge")
    record_decisions(
        log,
        duplicate_output,
        ["pkg.impl:dead_root"],
        decision="keep",
        reason="Manual tool.",
        today=TODAY,
    )

    text = summary_text(duplicate_output, load_decisions(log))

    orphans, duplicates = text.split("# Duplicate decisions")
    assert "# Orphan decisions" in orphans and "`pkg.impl:dead_root`" in orphans
    assert "- Duplicate members: 2" in duplicates
    assert "- Pending: 1" in duplicates
    assert "- Waiting for our approval: 1" in duplicates
    assert "`pkg.a:digest`" in duplicates and "sha256_file" in duplicates
    assert "pkg.a:digest" not in orphans


def test_the_summary_leaves_out_a_report_that_did_not_run(
    analysis_output: Path, tmp_path: Path
) -> None:
    """Keep the orphan summary when the duplicate report has no file yet."""

    text = summary_text(analysis_output, load_decisions(tmp_path / "decisions.jsonl"))

    assert "# Orphan decisions" in text
    assert "# Duplicate decisions" not in text
