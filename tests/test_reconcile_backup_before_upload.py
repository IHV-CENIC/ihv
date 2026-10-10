"""Regression coverage for the backup pre-upload reconcile CLI and installer contract."""

from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys

import pytest

from storage.scripts import reconcile_backup_before_upload as reconcile_cli
from storage.scripts import nightly_upload_state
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


def test_nightly_wrapper_runs_reconcile_and_forces_copy_only_upload() -> None:
    """The installed LaunchAgent reconciles before requesting an additive S3 backup."""

    script = Path("storage/macos/run-nightly-upload.sh").read_text(encoding="utf-8")
    reconcile_command = '"${python_cmd}" -m storage.scripts.reconcile_backup_before_upload'
    assert reconcile_command in script
    assert 'PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"' in script
    assert 'PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}"' in script
    assert "Python 3.11+ is required for the pre-upload reconcile" in script
    assert '/usr/bin/caffeinate -m -w "$$" &' in script
    assert "storage.scripts.nightly_upload_state" in script
    assert "storage.scripts.s3_operation_lock acquire" in script
    assert "storage.scripts.s3_operation_lock release" in script
    assert "storage/scripts/local_operation_lock.py" in script
    assert '--operation "nightly-upload"' in script
    assert 'begin_stage "coordination-wait"' in script
    assert 'begin_stage "pre-upload-reconcile"' in script
    assert 'begin_stage "upload"' in script
    assert 'write_stage_state "ok"' in script
    assert "export DELETE_REMOVED=0" in script
    assert "export DELETE_REMOVED=1" not in script
    assert 'upload_script="${here}/../scripts/upload_ihv_data.sh"' not in script
    assert 'payload_root="$(cd "${here}/../.." && pwd)"' not in script
    assert 'exec "${upload_script}"' not in script
    assert script.index(reconcile_command) < script.index('begin_stage "upload"')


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
        "align_local_sorted_to_s3_contracts.py",
        "nightly_upload_state.py",
        "local_operation_lock.py",
        "s3_operation_lock.py",
        "s3_operation_lock_stores.py",
    ):
        assert helper in installer
    assert '"${MACOS_INSTALL_REPO_ROOT}/common/json_helpers.py"' in installer
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/common/json_helpers.py"' in installer
    assert "preupload_reconcile_runtime.py" not in installer
    assert "scripts/preupload_reconcile_unsorted.py" not in installer
    assert "preupload_reconcile_actions.py" not in installer


def _verified_nightly_wheel_source(wheel_root: Path) -> dict[str, dict[str, object]]:
    """Verify every local distribution before the installer can consume it."""

    manifest = json.loads((wheel_root / "manifest.json").read_text(encoding="utf-8"))
    wheels = {item["filename"]: item for item in manifest["wheels"]}
    assert set(wheels) == {path.name for path in wheel_root.glob("*.whl")}
    for filename, item in wheels.items():
        content = (wheel_root / filename).read_bytes()
        assert len(content) == item["bytes"], filename
        assert hashlib.sha256(content).hexdigest() == item["sha256"], filename
    return wheels


def test_nightly_wheel_source_rejects_changed_bytes(tmp_path: Path) -> None:
    """A modified local distribution must fail before dependency installation."""

    wheel_root = Path(__file__).parent / "fixtures/nightly-upload-wheels"
    manifest = json.loads((wheel_root / "manifest.json").read_text(encoding="utf-8"))
    item = manifest["wheels"][0]
    (tmp_path / "manifest.json").write_text(json.dumps({"wheels": [item]}))
    content = (wheel_root / item["filename"]).read_bytes()
    (tmp_path / item["filename"]).write_bytes(bytes([content[0] ^ 1]) + content[1:])
    with pytest.raises(AssertionError, match=item["filename"]):
        _verified_nightly_wheel_source(tmp_path)


def test_installed_nightly_payload_imports_reconcile_and_lock_clis(tmp_path: Path) -> None:
    """Install real offline dependencies and import through the isolated payload venv."""

    repo_root = Path(__file__).resolve().parents[1]
    wheel_root = repo_root / "tests/fixtures/nightly-upload-wheels"
    wheels = _verified_nightly_wheel_source(wheel_root)
    install_root = tmp_path / "installed"
    install_report = tmp_path / "installed-packages.json"
    install_script = """
set -euo pipefail
MACOS_INSTALL_REPO_ROOT="$1"
MACOS_INSTALL_SOURCE_DIR="$1/storage/macos"
MACOS_INSTALL_SCRIPTS_DIR="$2/scripts"
MACOS_INSTALL_AGENT_DIR="$2/agents"
MACOS_INSTALL_LOGS_DIR="$2/logs"
mkdir -p "$MACOS_INSTALL_SCRIPTS_DIR" "$MACOS_INSTALL_AGENT_DIR" "$MACOS_INSTALL_LOGS_DIR"
python3() { "$IHV_TEST_PYTHON" "$@"; }
source "$1/storage/macos/install_macos_support.sh"
macos_install_nightly_payload
"""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("PIP_")
        and key not in {"PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"}
    }
    env.update(
        {
            "IHV_TEST_PYTHON": sys.executable,
            "PYTHONNOUSERSITE": "1",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_NO_INDEX": "1",
            "PIP_FIND_LINKS": str(wheel_root),
            "PIP_NO_CACHE_DIR": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PIP_REPORT": str(install_report),
        }
    )
    install_proc = subprocess.run(
        ["bash", "-c", install_script, "install-nightly", str(repo_root), str(install_root)],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert install_proc.returncode == 0, install_proc.stderr
    installed = json.loads(install_report.read_text(encoding="utf-8"))["install"]
    assert len(installed) == len(wheels)
    for item in installed:
        download = item["download_info"]
        filename = Path(download["url"]).name
        assert download["url"].startswith(wheel_root.as_uri() + "/")
        assert download["archive_info"]["hashes"]["sha256"] == wheels[filename]["sha256"]
        assert item["metadata"]["version"] == wheels[filename]["version"]
    payload_root = install_root / "scripts"
    installed_python = payload_root / "upload-venv/bin/python3"
    env["PYTHONPATH"] = str(payload_root)
    check_proc = subprocess.run(
        [str(installed_python), "-m", "pip", "check"],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert check_proc.returncode == 0, check_proc.stdout + check_proc.stderr
    for module_name in (
        "storage.scripts.reconcile_backup_before_upload",
        "storage.scripts.s3_operation_lock",
    ):
        import_proc = subprocess.run(
            [str(installed_python), "-m", module_name, "--help"],
            check=False,
            capture_output=True,
            text=True,
            cwd=tmp_path,
            env=env,
            timeout=30,
        )

        assert import_proc.returncode == 0, import_proc.stderr

    closure_proc = subprocess.run(
        [
            str(installed_python),
            "-c",
            "import boto3, json, storage.scripts.reconcile_backup_before_upload as cli, sys; "
            "print(json.dumps({'prefix': sys.prefix, 'base_prefix': sys.base_prefix, "
            "'boto3': boto3.__file__, 'cli': cli.__file__, 'paths': sys.path}))",
        ],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    closure = json.loads(closure_proc.stdout)
    assert closure["prefix"] != closure["base_prefix"]
    assert Path(closure["prefix"]) == payload_root / "upload-venv"
    assert Path(closure["boto3"]).is_relative_to(payload_root / "upload-venv")
    assert Path(closure["cli"]).is_relative_to(payload_root)
    assert str(repo_root) not in closure["paths"]
    assert not any(
        Path(path).is_relative_to(repo_root / ".venv") for path in closure["paths"] if path
    )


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


def test_nightly_upload_state_is_atomic_private_and_timestamped(tmp_path: Path) -> None:
    """Publish the watchdog contract on the internal disk with owner-only permissions."""

    state_file = tmp_path / "private" / "nightly-upload-state.json"
    nightly_upload_state.write_state(
        state_file,
        status="running",
        stage="pre-upload-reconcile",
        run_started_at="2026-08-24T09:00:04Z",
        stage_started_at="2026-08-24T09:00:05Z",
        pid=1234,
        reason="fetching reports and reconciling external storage",
    )

    payload = json.loads(state_file.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["status"] == "running"
    assert payload["stage"] == "pre-upload-reconcile"
    assert payload["pid"] == 1234
    assert payload["updated_at"].endswith("Z")
    assert stat.S_IMODE(state_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(state_file.parent.stat().st_mode) == 0o700


def test_nightly_upload_state_rejects_invalid_contract(tmp_path: Path) -> None:
    """Reject unknown states and timestamps before publishing watchdog input."""

    with pytest.raises(ValueError, match="unsupported nightly-upload status"):
        nightly_upload_state.write_state(
            tmp_path / "state.json",
            status="stalled",
            stage="reconcile",
            run_started_at="2026-08-24T09:00:04Z",
            stage_started_at="2026-08-24T09:00:05Z",
            pid=1234,
            reason="test",
        )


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


@pytest.mark.parametrize(
    "upload_exit,full_audit,audit_exit", [(0, "0", 0), (9, "0", 0), (0, "1", 0), (0, "1", 7)]
)
def test_nightly_durable_claim_releases_only_after_success(
    tmp_path: Path, upload_exit: int, full_audit: str, audit_exit: int
) -> None:
    """Run the installed wrapper and retain ownership when the upload fails."""
    import shutil

    root = tmp_path / "payload"
    root.mkdir()
    shutil.copyfile("storage/macos/run-nightly-upload.sh", root / "run-nightly-upload.sh")
    for name in (
        "reconcile_backup_before_upload",
        "nightly_upload_state",
        "s3_operation_lock",
        "local_operation_lock",
    ):
        p = root / "storage/scripts" / f"{name}.py"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
    uploader = root / "upload_ihv_data.sh"
    uploader.write_text(
        "#!/bin/bash\n"
        f'echo "$UPLOAD_MODE" >> "{tmp_path}/modes.txt"\n'
        f'if [[ "$UPLOAD_MODE" == audit ]]; then exit {audit_exit}; fi\n'
        f"exit {upload_exit}\n"
    )
    uploader.chmod(0o755)
    fake_python = root / "python-fixture"
    calls = tmp_path / "calls.jsonl"
    fake_python.write_text(
        f"#!{sys.executable}\n"
        "import json,sys\n"
        f'with open({str(calls)!r}, "a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n'
        'if "acquire" in sys.argv: print("fixture-token")\n'
    )
    fake_python.chmod(0o755)
    result = subprocess.run(
        ["bash", str(root / "run-nightly-upload.sh")],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "IHV_PYTHON": str(fake_python),
            "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD": "1",
            "PREUPLOAD_RECONCILE": "0",
            "NIGHTLY_UPLOAD_DISABLE_CAFFEINATE": "1",
            "NIGHTLY_UPLOAD_FULL_AUDIT": full_audit,
        },
    )
    assert result.returncode == upload_exit, result.stderr
    modes = (tmp_path / "modes.txt").read_text().splitlines()
    assert modes == ["copy"]  # Legacy FULL_AUDIT overrides cannot rejoin the two jobs.
    arguments = [json.loads(line) for line in calls.read_text().splitlines()]
    acquire = next(args for args in arguments if "acquire" in args)
    assert "--hold-until-release" in acquire
    releases = [args for args in arguments if "release" in args]
    assert len(releases) == (1 if upload_exit == 0 else 0)
