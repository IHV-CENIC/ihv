"""Regression coverage for pre-upload reconcile report retrieval boundaries."""

from __future__ import annotations

from pathlib import Path

import pytest

from storage.scripts import preupload_reconcile_reports as reconcile_reports
from storage.scripts import preupload_reconcile_sorted as reconcile_sorted
from storage.scripts import preupload_reconcile_unsorted as reconcile_unsorted
from storage.scripts import preupload_reconcile_unsorted_report as unsorted_report


def test_preupload_reconcile_owners_expose_only_direct_operations() -> None:
    """Report fetches and the two reconciliation modes retain separate public surfaces."""

    for module, names, hidden_names in (
        (reconcile_reports, {"fetch_report"}, {"normalize_report_uri", "run_command"}),
        (
            reconcile_unsorted,
            {"reconcile_processed_unsorted_sources"},
            {"load_processed_unsorted_plans", "move_local_path", "same_file_contents"},
        ),
        (
            unsorted_report,
            {"ProcessedUnsortedSourcePlan", "load_processed_unsorted_plans"},
            {"move_local_path", "same_file_contents"},
        ),
        (
            reconcile_sorted,
            {"apply_sorted_move_plans_with_rclone", "reconcile_sorted_prefix_moves"},
            {"list_local_entries", "plan_prefix_alignment", "run_command"},
        ),
    ):
        assert set(module.__all__) == names
        for name in hidden_names:
            assert name not in module.__dict__

    unsorted_source = Path(reconcile_unsorted.__file__).read_text(encoding="utf-8")
    assert "json.loads" not in unsorted_source
    assert "_safe_relative_path" not in unsorted_source


def test_fetch_report_returns_local_artifacts_and_optional_absence(tmp_path: Path) -> None:
    """Local report paths avoid rclone and may be absent when optional."""

    report = tmp_path / "sorting-copy-report.json"
    report.write_text("{}", encoding="utf-8")

    assert (
        reconcile_reports.fetch_report(
            str(report),
            tmp_path / "downloaded.json",
            required=True,
            rclone_bin="rclone",
        )
        == report
    )
    assert (
        reconcile_reports.fetch_report(
            str(tmp_path / "missing.json"),
            tmp_path / "downloaded.json",
            required=False,
            rclone_bin="rclone",
        )
        is None
    )


def test_fetch_report_copies_remote_artifacts_and_requires_a_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Remote reports use the direct rclone owner and reject missing required output."""

    destination = tmp_path / "reports" / "sorting-copy-report.json"
    commands: list[list[str]] = []

    def fake_run(command: list[str]) -> None:
        commands.append(command)
        destination.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(reconcile_reports, "_run_command", fake_run)

    assert (
        reconcile_reports.fetch_report(
            "s3://ihv-cenic/IHV_UPLOAD/reports/sorting-copy-report.json",
            destination,
            required=True,
            rclone_bin="rclone",
        )
        == destination
    )
    assert commands[0][:2] == ["rclone", "copyto"]
    assert commands[0][-1] == str(destination)

    destination.unlink()
    monkeypatch.setattr(reconcile_reports, "_run_command", lambda _command: None)
    with pytest.raises(RuntimeError, match="required report was not fetched"):
        reconcile_reports.fetch_report(
            "s3://ihv-cenic/IHV_UPLOAD/reports/sorting-copy-report.json",
            destination,
            required=True,
            rclone_bin="rclone",
        )
