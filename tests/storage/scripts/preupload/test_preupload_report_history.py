"""Each unchanged reconcile report is stored once across the run folders."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from storage.scripts.preupload import preupload_report_history as history
from storage.scripts.preupload import reconcile_backup_before_upload as reconcile_cli

COPY = "sorting-copy-report.json"
AUDIT = "preupload-reconcile-report.json"


def _report(root: Path, run: str, name: str, text: str) -> Path:
    path = root / run / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_an_unchanged_report_shares_the_last_copy(tmp_path: Path) -> None:
    """A report with the bytes of the last run becomes a link, with its path and bytes kept."""

    earlier = _report(tmp_path, "20261223T100000Z", COPY, '{"a": 1}')
    _report(tmp_path, "20261223T120000Z", AUDIT, "{}")
    latest = _report(tmp_path, "20261224T100000Z", COPY, '{"a": 1}')

    assert history.share_unchanged_report(latest) == earlier
    assert os.path.samefile(latest, earlier)
    assert latest.read_text() == '{"a": 1}'
    assert not list(latest.parent.glob(".*.link"))


def test_a_changed_or_first_report_keeps_its_own_copy(tmp_path: Path) -> None:
    """Other bytes, or no earlier run, leave the fetched copy as it is."""

    first = _report(tmp_path, "20261222T100000Z", COPY, '{"a": 1}')
    changed = _report(tmp_path, "20261223T100000Z", COPY, '{"a": 2}')

    assert history.share_unchanged_report(first) is None
    assert history.share_unchanged_report(changed) is None
    assert not os.path.samefile(first, changed)


def test_plan_and_apply_link_each_later_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Apply links each repeat to its first copy and needs the sum of the plan file."""

    root = tmp_path / "reports"
    first = _report(root, "20261220T100000Z", COPY, "A")
    _report(root, "20261221T100000Z", COPY, "A")
    other = _report(root, "20261222T100000Z", COPY, "B")
    _report(root, "20261223T100000Z", COPY, "A")
    _report(root, "20261221T100000Z", AUDIT, "same")
    _report(root, "20261222T100000Z", AUDIT, "same")
    plan_file = tmp_path / "plan.json"

    digest = history.write_plan(root, plan_file)
    entries = history.read_plan(root, plan_file, digest)

    assert [(e.path, e.kept) for e in entries] == [
        ("20261221T100000Z/" + COPY, "20261220T100000Z/" + COPY),
        ("20261223T100000Z/" + COPY, "20261220T100000Z/" + COPY),
    ]
    with pytest.raises(history.PlanRefused):
        history.read_plan(root, plan_file, "0" * 64)
    with pytest.raises(history.PlanRefused):
        history.read_plan(tmp_path, plan_file, digest)

    assert history.apply_plan(root, entries) == 0
    for run in ("20261221T100000Z", "20261223T100000Z"):
        assert os.path.samefile(root / run / COPY, first)
    assert not os.path.samefile(other, first)
    assert not os.path.samefile(
        root / "20261221T100000Z" / AUDIT, root / "20261222T100000Z" / AUDIT
    )
    assert "Linked 2 of 2 copies, 2 bytes." in capsys.readouterr().out
    assert history.plan_entries(root) == []


def test_apply_stops_at_a_copy_that_changed_after_the_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A copy rewritten after the plan stays, and apply links nothing after it."""

    root = tmp_path / "reports"
    _report(root, "20261220T100000Z", COPY, "A")
    changed = _report(root, "20261221T100000Z", COPY, "A")
    later = _report(root, "20261222T100000Z", COPY, "A")
    entries = history.plan_entries(root)
    changed.unlink()
    changed.write_text("C")

    assert history.apply_plan(root, entries) == 1
    out = capsys.readouterr().out
    assert "skipped 20261221T100000Z/" + COPY in out
    assert "not reached 20261222T100000Z/" + COPY in out
    assert changed.read_text() == "C"
    assert os.stat(later).st_nlink == 1


def test_main_stores_an_unchanged_fetched_report_once(monkeypatch, tmp_path: Path) -> None:
    """The nightly run links a repeat fetch to the last run and names it in the audit."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()
    reports = tmp_path / "work/reports"
    earlier = _report(reports, "20261223T100000Z", COPY, '{"operations": []}')
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(reconcile_cli, "utc_now_compact", lambda: "20261224T100000Z")

    def fake_fetch(_uri, destination: Path, **_kwargs) -> Path:
        """Write the same report bytes that the last run fetched."""
        destination.write_text('{"operations": []}')
        return destination

    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)
    monkeypatch.setattr(
        reconcile_cli._unsorted_execution,
        "execute_processed_unsorted_plans",
        lambda *_args, **_kwargs: [],
    )

    exit_code = reconcile_cli.main(
        [
            "--local-root",
            str(local_root),
            "--work-dir",
            str(tmp_path / "work"),
            "--copy-report-uri",
            "s3:copy",
            "--skip-sorted-alignment",
        ]
    )

    run = reports / "20261224T100000Z"
    assert exit_code == 0
    assert os.path.samefile(run / COPY, earlier)
    audit = json.loads((run / AUDIT).read_text())
    assert audit["shared_reports"] == {COPY: str(earlier)}
