"""Tests for the shared JSON report emission and report-command lifecycle."""

from __future__ import annotations

from pathlib import Path

import pytest

from common.io import json_helpers
from common.io.json_helpers import emit_json_report


def test_emit_json_report_writes_and_prints_one_sorted_payload(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep durable operator reports and their stdout representation synchronized."""

    path = tmp_path / "nested" / "report.json"

    emit_json_report({"z": 1, "a": 2}, output_path=path)

    expected = '{\n  "a": 2,\n  "z": 1\n}\n'
    assert path.read_text(encoding="utf-8") == expected
    assert capsys.readouterr().out == expected


def test_emit_json_report_allows_stdout_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Preserve commands whose durable report path is optional."""

    emit_json_report({"status": "planned"})

    assert capsys.readouterr().out == '{\n  "status": "planned"\n}\n'


def test_emit_json_report_can_preserve_insertion_order(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep legacy report field order identical in artifacts and operator output."""

    path = tmp_path / "report.json"

    emit_json_report(
        {"z": 1, "a": 2},
        output_path=path,
        create_parents=False,
        sort_keys=False,
    )

    expected = '{\n  "z": 1,\n  "a": 2\n}\n'
    assert path.read_text(encoding="utf-8") == expected
    assert capsys.readouterr().out == expected


def test_emit_json_report_can_preserve_a_caller_owned_parent_path_contract(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Do not create missing report parents for commands that historically required them."""

    path = tmp_path / "missing" / "report.json"

    with pytest.raises(FileNotFoundError):
        emit_json_report(
            {"status": "complete"},
            output_path=path,
            create_parents=False,
        )

    assert capsys.readouterr().out == ""
    assert not path.parent.exists()


def test_run_json_report_command_emits_report_and_selects_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Share successful report emission while retaining caller-owned status policy."""

    path = tmp_path / "report.json"

    result = json_helpers.run_json_report_command(
        lambda: {"status": "pending"},
        output_path=path,
        failure_prefix="Probe failed",
        exit_code=lambda report: 4 if report["status"] == "pending" else 0,
    )

    assert result == 4
    assert path.read_text(encoding="utf-8") == '{\n  "status": "pending"\n}\n'
    assert capsys.readouterr().out == '{\n  "status": "pending"\n}\n'


def test_run_json_report_command_maps_only_selected_errors_to_stderr(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep expected collection failures out of artifacts and canonical stdout."""

    def fail_collection() -> dict[str, str]:
        """Raise one command-handled collection error."""
        raise ValueError("missing evidence")

    path = tmp_path / "report.json"
    result = json_helpers.run_json_report_command(
        fail_collection,
        output_path=path,
        failure_prefix="Probe failed",
    )

    captured = capsys.readouterr()
    assert result == 1
    assert captured.out == ""
    assert captured.err == "Probe failed: missing evidence\n"
    assert not path.exists()
