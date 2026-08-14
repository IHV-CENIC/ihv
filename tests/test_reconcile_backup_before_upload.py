"""Regression coverage for the backup pre-upload reconcile CLI and installer contract."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pytest

from storage.scripts import reconcile_backup_before_upload as reconcile_cli
from storage.scripts.preupload_reconcile_rclone import relative_key_under_prefix, rclone_env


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


def test_nightly_wrapper_runs_reconcile_and_enables_versioned_delete() -> None:
    """The installed LaunchAgent reconciles before requesting guarded versioned deletes."""

    script = Path("storage/macos/run-nightly-upload.sh").read_text(encoding="utf-8")
    reconcile_command = '"${python_cmd}" -m storage.scripts.reconcile_backup_before_upload'
    assert reconcile_command in script
    assert 'PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"' in script
    assert 'PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}"' in script
    assert "Python 3.11+ is required for the pre-upload reconcile" in script
    assert "export DELETE_REMOVED=1" in script
    assert "export DELETE_REMOVED=0" not in script
    assert 'upload_script="${here}/../scripts/upload_ihv_data.sh"' not in script
    assert 'payload_root="$(cd "${here}/../.." && pwd)"' not in script
    assert script.index(reconcile_command) < script.index('exec "${upload_script}"')


def test_nightly_installer_support_copies_the_reconcile_package() -> None:
    """The installed backup CLI keeps package ownership without loose sibling copies."""

    installer = Path("storage/macos/install_macos_support.sh").read_text(encoding="utf-8")

    assert 'mkdir -p "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts"' in installer
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/storage/${package_file}"' in installer
    assert "nightly-upload payload was not installed completely" in installer
    for helper in (
        "local_files.py",
        "preupload_reconcile_reports.py",
        "preupload_reconcile_unsorted_candidates.py",
        "preupload_reconcile_unsorted_execution.py",
        "preupload_reconcile_unsorted_report.py",
        "preupload_reconcile_sorted.py",
        "preupload_reconcile_local.py",
        "preupload_reconcile_rclone.py",
    ):
        assert helper in installer
    assert "preupload_reconcile_runtime.py" not in installer
    assert "scripts/preupload_reconcile_unsorted.py" not in installer
    assert "preupload_reconcile_actions.py" not in installer


def test_storage_reconcile_entrypoints_are_package_only() -> None:
    """Run both storage CLIs through their direct package module paths."""

    repo_root = Path(__file__).resolve().parents[1]
    for module_name, source_name in (
        (
            "storage.scripts.reconcile_backup_before_upload",
            "reconcile_backup_before_upload.py",
        ),
        ("storage.scripts.align_local_sorted_to_s3", "align_local_sorted_to_s3.py"),
    ):
        source = (repo_root / "storage" / "scripts" / source_name).read_text(encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", module_name, "--help"],
            check=False,
            capture_output=True,
            text=True,
            cwd=repo_root,
        )

        assert "sys.path.insert" not in source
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
) -> None:
    """A required run cannot silently skip the sorted-prefix report fetch."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()
    work_dir = tmp_path / "work"
    fetched = {
        "copy": tmp_path / "sorting-copy-report.json",
        "mismatch": tmp_path / "sorted-media-mismatch-apply-report.json",
    }
    required_calls: list[tuple[str, bool]] = []
    processed_plan = object()
    execution_calls: list[tuple[object, object]] = []

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        del rclone_bin
        required_calls.append((uri, required))
        return fetched[uri]

    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)

    def fake_load(copy_report, *, s3_prefix):
        assert copy_report == fetched["copy"]
        assert s3_prefix == "IHV_UPLOAD"
        return (processed_plan,)

    def fake_execute(plans, execution):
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


def test_main_returns_report_failure_before_local_reconciliation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """A missing required alignment report stops the run before local moves."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()

    def fake_fetch(uri, _destination, *, required, rclone_bin):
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
