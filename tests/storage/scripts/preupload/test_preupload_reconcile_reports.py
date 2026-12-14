"""Regression coverage for pre-upload reconcile report retrieval boundaries."""

from __future__ import annotations

from pathlib import Path

import pytest

from storage.scripts.preupload import local_files
from storage.scripts.preupload import preupload_reconcile_local as reconcile_local
from storage.scripts.preupload import preupload_reconcile_rclone as reconcile_rclone
from storage.scripts.preupload import preupload_reconcile_reports as reconcile_reports
from storage.scripts.preupload import preupload_reconcile_sorted as reconcile_sorted
from storage.scripts.preupload import (
    preupload_reconcile_unsorted_candidates as unsorted_candidates,
)
from storage.scripts.preupload import (
    preupload_reconcile_unsorted_execution as unsorted_execution,
)
from storage.scripts.preupload import preupload_reconcile_unsorted_report as unsorted_report


def test_preupload_reconcile_owners_expose_only_direct_operations() -> None:
    """Report, candidate, execution, and sorted owners retain direct public surfaces."""

    assert set(reconcile_local.__all__) == {
        "MoveResult",
        "move_local_path",
        "remove_local_duplicate",
    }
    assert set(local_files.__all__) == {
        "prune_empty_directories",
        "same_file_contents",
        "unique_path",
    }
    assert set(reconcile_rclone.__all__) == {
        "CommandRunner",
        "is_remote_uri",
        "normalize_report_uri",
        "relative_key_under_prefix",
        "rclone_env",
        "rclone_s3_uri",
        "run_command",
    }
    assert "run_command" not in reconcile_local.__dict__
    assert "move_local_path" not in reconcile_rclone.__dict__
    for name in local_files.__all__:
        assert name not in reconcile_local.__dict__
    assert not (
        Path(reconcile_local.__file__).parent / "preupload_reconcile_runtime.py"
    ).exists()

    for module, names, hidden_names in (
        (reconcile_reports, {"fetch_report"}, {"normalize_report_uri", "run_command"}),
        (
            unsorted_candidates,
            {"local_reconcile_candidates", "remove_identical_quarantine_duplicates"},
            {"move_local_path", "remove_local_duplicate", "same_file_contents"},
        ),
        (
            unsorted_execution,
            {"ProcessedUnsortedExecutionContext", "execute_processed_unsorted_plans"},
            {"load_processed_unsorted_plans", "local_reconcile_candidates", "run_command"},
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

    unsorted_execution_source = Path(unsorted_execution.__file__).read_text(encoding="utf-8")
    assert "json.loads" not in unsorted_execution_source
    assert "_safe_relative_path" not in unsorted_execution_source
    assert "def local_reconcile_candidates" not in unsorted_execution_source
    assert not (
        Path(unsorted_execution.__file__).parent / "preupload_reconcile_unsorted.py"
    ).exists()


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


def test_rclone_report_uri_normalization_reuses_canonical_s3_parsing() -> None:
    """S3 reports normalize redundant key separators before rclone translation."""

    assert (
        reconcile_rclone.normalize_report_uri(
            " s3://ihv-cenic//IHV_UPLOAD/reports/report.json "
        )
        == ":s3:ihv-cenic/IHV_UPLOAD/reports/report.json"
    )
    assert reconcile_rclone.normalize_report_uri("local/report.json") == "local/report.json"
    source = Path(reconcile_rclone.__file__).read_text(encoding="utf-8")
    assert 'removeprefix("s3://")' not in source
    assert "_parse_s3_uri" in source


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
