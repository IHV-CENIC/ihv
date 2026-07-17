"""Regression coverage for the backup pre-upload reconcile CLI and installer contract."""

from __future__ import annotations

from pathlib import Path

import pytest

import reconcile_backup_before_upload as reconcile_cli
from preupload_reconcile_runtime import relative_key_under_prefix, rclone_env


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


def test_nightly_wrapper_runs_reconcile_and_clears_delete() -> None:
    """The installed LaunchAgent wrapper reconciles before the non-deleting upload."""

    script = Path("storage/macos/run-nightly-upload.sh").read_text(encoding="utf-8")
    assert '"${reconcile_script}"' in script
    assert 'PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}"' in script
    assert "export DELETE_REMOVED=0" in script
    assert script.index('"${reconcile_script}"') < script.index('exec "${upload_script}"')


def test_nightly_installer_support_copies_each_direct_reconcile_owner() -> None:
    """The installed backup CLI must retain every direct sibling dependency."""

    installer = Path("storage/macos/install_macos_support.sh").read_text(encoding="utf-8")

    for helper in (
        "preupload_reconcile_reports.py",
        "preupload_reconcile_unsorted.py",
        "preupload_reconcile_sorted.py",
        "preupload_reconcile_runtime.py",
    ):
        assert helper in installer
    assert "preupload_reconcile_actions.py" not in installer


def test_sorted_alignment_requirement_is_independent_of_copy_requirement(monkeypatch) -> None:
    """The normal required mode does not require an absent correction report."""

    monkeypatch.delenv("PREUPLOAD_RECONCILE_REQUIRED", raising=False)
    monkeypatch.delenv("PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED", raising=False)

    args = reconcile_cli.parse_args(["--required"])
    alignment_args = reconcile_cli.parse_args(["--require-sorted-alignment"])

    assert args.required is True
    assert args.require_sorted_alignment is False
    assert alignment_args.require_sorted_alignment is True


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

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        del rclone_bin
        required_calls.append((uri, required))
        return fetched[uri]

    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)
    monkeypatch.setattr(
        reconcile_cli,
        "reconcile_processed_unsorted_sources",
        lambda *_args, **_kwargs: [],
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
        reconcile_cli,
        "reconcile_processed_unsorted_sources",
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
