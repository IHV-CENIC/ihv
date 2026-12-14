"""Pre-upload reconcile defaults, required reports, and package entrypoints."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from storage.scripts.preupload import reconcile_backup_before_upload as reconcile_cli
from storage.scripts.preupload.preupload_reconcile_rclone import (
    rclone_env,
    relative_key_under_prefix,
)


def test_relative_key_under_prefix_and_rclone_env_defaults() -> None:
    """Path and rclone-env helpers match the backup upload layout."""

    assert (
        relative_key_under_prefix(
            "IHV_UPLOAD/_unsorted/I360/file.insv",
            "IHV_UPLOAD",
        )
        == "_unsorted/I360/file.insv"
    )
    assert relative_key_under_prefix("OTHER/_unsorted/file.insv", "IHV_UPLOAD") is None

    env = rclone_env({"S3_ENDPOINT_URL": "https://s3.example.test"})
    assert env["RCLONE_S3_PROVIDER"] == "Ceph"
    assert env["RCLONE_S3_ENV_AUTH"] == "true"
    assert env["RCLONE_S3_ENDPOINT"] == "https://s3.example.test"
    assert env["RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS"] == "false"
    assert (
        rclone_env({"RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS": "true"})[
            "RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS"
        ]
        == "true"
    )


def test_storage_reconcile_entrypoint_is_package_only() -> None:
    """Run the storage reconcile CLI through its direct package module path."""

    repo_root = Path(__file__).resolve().parents[4]
    source_path = repo_root / "storage/scripts/preupload/reconcile_backup_before_upload.py"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "storage.scripts.preupload.reconcile_backup_before_upload",
            "--help",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=repo_root,
    )

    assert "sys.path.insert" not in source_path.read_text(encoding="utf-8")
    assert proc.returncode == 0, proc.stderr


def test_sorted_alignment_requirement_is_independent_of_copy_requirement(monkeypatch) -> None:
    """The normal required mode does not require an absent correction report."""

    monkeypatch.delenv("PREUPLOAD_RECONCILE_REQUIRED", raising=False)
    monkeypatch.delenv("PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED", raising=False)

    args = reconcile_cli.parse_args(["--required"])
    alignment_args = reconcile_cli.parse_args(["--require-sorted-alignment"])

    assert args.required is True
    assert args.require_sorted_alignment is False
    assert alignment_args.require_sorted_alignment is True


def test_reconcile_defaults_canonical_storage_to_the_sibling_ihv_tree(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """The raw upload and canonical sorted paths remain separate local trees."""

    raw_root = tmp_path / "IHV-UPLOAD"
    monkeypatch.setenv("LOCAL_DIR", str(raw_root))
    monkeypatch.delenv("SORTED_LOCAL_DIR", raising=False)

    args = reconcile_cli.parse_args([])

    assert Path(args.local_root) == raw_root
    assert Path(args.sorted_root) == tmp_path / "IHV/SORTED/BLOCKS"


def test_reconcile_default_raw_root_uses_the_studio_external_drive(monkeypatch) -> None:
    """The backup reconcile defaults to the current external-drive topology."""

    monkeypatch.delenv("LOCAL_DIR", raising=False)

    args = reconcile_cli.parse_args([])

    assert Path(args.local_root) == Path("/Volumes/ihv-studio-ext/IHV-UPLOAD")


def test_reconcile_holds_duplicates_beside_the_upload_tree(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """The holding folder defaults to a sibling of the upload tree and accepts an override."""

    monkeypatch.setenv("LOCAL_DIR", str(tmp_path / "IHV-UPLOAD"))
    monkeypatch.delenv("PREUPLOAD_RECONCILE_HOLD_ROOT", raising=False)

    assert Path(reconcile_cli.parse_args([]).hold_root) == tmp_path / "IHV-UPLOAD-HOLD"

    monkeypatch.setenv("PREUPLOAD_RECONCILE_HOLD_ROOT", str(tmp_path / "hold"))

    assert Path(reconcile_cli.parse_args([]).hold_root) == tmp_path / "hold"


def test_main_holds_duplicates_below_the_run_stamp(monkeypatch, tmp_path: Path) -> None:
    """Each run holds duplicates below reconcile/<run stamp> and records that folder."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text('{"operations": []}')
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(reconcile_cli, "utc_now_compact", lambda: "20261214T174521Z")
    monkeypatch.setattr(reconcile_cli, "fetch_report", lambda *_args, **_kwargs: copy_report)
    contexts: list[object] = []

    def fake_execute(_plans, execution):
        """Record the execution context without moving local files."""
        contexts.append(execution)
        return []

    monkeypatch.setattr(
        reconcile_cli._unsorted_execution,
        "execute_processed_unsorted_plans",
        fake_execute,
    )

    exit_code = reconcile_cli.main(
        [
            "--local-root",
            str(local_root),
            "--work-dir",
            str(tmp_path / "work"),
            "--hold-root",
            str(tmp_path / "IHV-UPLOAD-HOLD"),
            "--copy-report-uri",
            "copy",
            "--skip-sorted-alignment",
        ]
    )

    hold_run = tmp_path / "IHV-UPLOAD-HOLD/reconcile/20261214T174521Z"
    audit_path = tmp_path / "work/reports/20261214T174521Z/preupload-reconcile-report.json"
    assert exit_code == 0
    assert [getattr(context, "hold_root", None) for context in contexts] == [hold_run]
    assert json.loads(audit_path.read_text())["hold_root"] == str(hold_run)
    assert not hold_run.exists()


def test_required_reconcile_cannot_skip_sorted_alignment(monkeypatch) -> None:
    """Required mode rejects an explicit alignment bypass."""

    monkeypatch.delenv("PREUPLOAD_RECONCILE_REQUIRED", raising=False)
    monkeypatch.delenv("PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED", raising=False)

    with pytest.raises(SystemExit):
        reconcile_cli.parse_args(
            ["--required", "--require-sorted-alignment", "--skip-sorted-alignment"]
        )


def test_main_passes_required_mode_to_both_report_fetches(
    monkeypatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A required run cannot silently skip the sorted-prefix report fetch."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()
    work_dir = tmp_path / "work"
    fetched = {
        "copy": tmp_path / "sorting-copy-report.json",
        "mismatch": tmp_path / "sorted-media-mismatch-apply-report.json",
    }
    fetched["copy"].write_text('{"operations": []}')
    monkeypatch.setenv("HOME", str(tmp_path))
    required_calls: list[tuple[str, bool]] = []
    processed_plan = object()
    execution_calls: list[tuple[object, object]] = []

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        """Record required flags and return the selected report fixture."""
        del rclone_bin
        required_calls.append((uri, required))
        return fetched[uri]

    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)

    def fake_load(copy_report, *, s3_prefix):
        """Check copy-report identity and return the selected plan."""
        assert copy_report == fetched["copy"]
        assert s3_prefix == "IHV_UPLOAD"
        return (processed_plan,)

    def fake_execute(plans, execution):
        """Record plans and context without moving local files."""
        execution_calls.append((plans, execution))
        return []

    monkeypatch.setattr(
        reconcile_cli._unsorted_report,
        "load_processed_unsorted_plans",
        fake_load,
    )
    monkeypatch.setattr(
        reconcile_cli._unsorted_execution,
        "execute_processed_unsorted_plans",
        fake_execute,
    )
    monkeypatch.setattr(
        reconcile_cli,
        "reconcile_sorted_prefix_moves",
        lambda *_args, **_kwargs: ([], {}),
    )

    assert (
        reconcile_cli.main(
            [
                "--local-root",
                str(local_root),
                "--work-dir",
                str(work_dir),
                "--copy-report-uri",
                "copy",
                "--sorted-mismatch-report-uri",
                "mismatch",
                "--required",
                "--require-sorted-alignment",
            ]
        )
        == 0
    )
    assert required_calls == [("copy", True), ("mismatch", True)]
    assert execution_calls[0][0] == (processed_plan,)
    assert isinstance(
        execution_calls[0][1],
        reconcile_cli._unsorted_execution.ProcessedUnsortedExecutionContext,
    )
    captured = capsys.readouterr()
    assert "Pre-upload reconcile stage: report-directory started at " in captured.err
    assert "Pre-upload reconcile stage: audit-write completed at " in captured.err


def test_main_returns_report_failure_before_local_reconciliation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """A missing required alignment report stops the run before local moves."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        """Reject the required mismatch report before any local reconciliation."""
        del required, rclone_bin
        if uri == "mismatch":
            raise RuntimeError("required report was not fetched")
        return tmp_path / "sorting-copy-report.json"

    reconcile_calls: list[object] = []
    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)
    monkeypatch.setattr(
        reconcile_cli._unsorted_execution,
        "execute_processed_unsorted_plans",
        lambda *_args, **_kwargs: reconcile_calls.append("copy") or [],
    )

    assert (
        reconcile_cli.main(
            [
                "--local-root",
                str(local_root),
                "--work-dir",
                str(tmp_path / "work"),
                "--copy-report-uri",
                "copy",
                "--sorted-mismatch-report-uri",
                "mismatch",
                "--required",
                "--require-sorted-alignment",
            ]
        )
        == 3
    )
    assert reconcile_calls == []
