"""Offline nightly payload installation, private state, and durable claims."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

from storage.scripts.nightly_upload import nightly_upload_state
from tests.support.shell_script_test_support import write_executable


def test_nightly_wrapper_runs_reconcile_and_forces_copy_only_upload() -> None:
    """The installed LaunchAgent reconciles before requesting an additive S3 backup."""

    script = Path("storage/macos/run-nightly-upload.sh").read_text(encoding="utf-8")
    reconcile_command = (
        '"${python_cmd}" -m storage.scripts.preupload.reconcile_backup_before_upload'
    )
    assert reconcile_command in script
    assert 'PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"' in script
    assert 'PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}"' in script
    assert "Python 3.11+ is required for the pre-upload reconcile" in script
    assert '/usr/bin/caffeinate -m -w "$$" &' in script
    assert "storage.scripts.nightly_upload.nightly_upload_state" in script
    assert "storage.scripts.locks.s3_operation_lock acquire" in script
    assert "storage.scripts.locks.s3_operation_lock release" in script
    assert "storage/scripts/locks/local_operation_lock.py" in script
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
    payload = Path("storage/macos/payloads/nightly-upload.list").read_text(encoding="utf-8")
    staged = {Path(path).name for path in payload.split()}

    assert 'macos_install_source_list "nightly-upload"' in installer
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
        "preupload_reconcile_sorted_plan.py",
        "nightly_upload_state.py",
        "upload_baseline_plan.py",
        "local_operation_lock.py",
        "s3_operation_lock.py",
        "s3_operation_lock_stores.py",
        "json_helpers.py",
        "duplicate_removal.py",
        "removal_ledger.py",
        "archive_parity.py",
        "metadata_file_contracts.py",
    ):
        assert helper in staged
    assert "preupload_reconcile_runtime.py" not in staged
    assert "preupload_reconcile_unsorted.py" not in staged
    assert "preupload_reconcile_actions.py" not in staged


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

    wheel_root = Path(__file__).parents[3] / "fixtures/nightly-upload-wheels"
    manifest = json.loads((wheel_root / "manifest.json").read_text(encoding="utf-8"))
    item = manifest["wheels"][0]
    (tmp_path / "manifest.json").write_text(json.dumps({"wheels": [item]}))
    content = (wheel_root / item["filename"]).read_bytes()
    (tmp_path / item["filename"]).write_bytes(bytes([content[0] ^ 1]) + content[1:])
    with pytest.raises(AssertionError, match=item["filename"]):
        _verified_nightly_wheel_source(tmp_path)


def test_installed_nightly_payload_imports_reconcile_and_lock_clis(tmp_path: Path) -> None:
    """Install real offline dependencies and import through the isolated payload venv."""

    repo_root = Path(__file__).resolve().parents[4]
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
            "IHV_MAC_PYTHON": sys.executable,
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
        "storage.scripts.preupload.reconcile_backup_before_upload",
        "storage.scripts.locks.s3_operation_lock",
        "storage.scripts.removals.duplicate_removal",
        "storage.scripts.archive_parity.archive_parity",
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
            "import boto3, json, sys; "
            "import storage.scripts.preupload.reconcile_backup_before_upload as cli; "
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


def _run_nightly_wrapper(
    tmp_path: Path, uploader_body: str, **environment: str
) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    """Run the installed wrapper with a fixture uploader and a Python that logs each call."""
    import shutil

    root = tmp_path / "payload"
    root.mkdir()
    shutil.copyfile("storage/macos/run-nightly-upload.sh", root / "run-nightly-upload.sh")
    for name in (
        "preupload/reconcile_backup_before_upload",
        "nightly_upload/nightly_upload_state",
        "locks/s3_operation_lock",
        "locks/local_operation_lock",
    ):
        p = root / "storage/scripts" / f"{name}.py"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
    write_executable(root / "upload_ihv_data.sh", "#!/bin/bash\n" + uploader_body)
    fake_python = root / "python-fixture"
    calls = tmp_path / "calls.jsonl"
    write_executable(
        fake_python,
        f"#!{sys.executable}\n"
        "import json,sys\n"
        f'with open({str(calls)!r}, "a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n'
        'if "acquire" in sys.argv: print("fixture-token")\n',
    )
    result = subprocess.run(
        ["bash", str(root / "run-nightly-upload.sh")],
        capture_output=True,
        text=True,
        timeout=60,
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "IHV_PYTHON": str(fake_python),
            "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD": "1",
            "PREUPLOAD_RECONCILE": "0",
            "NIGHTLY_UPLOAD_DISABLE_CAFFEINATE": "1",
            "NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS": "0",
            **environment,
        },
    )
    lines = calls.read_text().splitlines() if calls.exists() else []
    return result, [json.loads(line) for line in lines]


def _states(calls: list[list[str]]) -> list[dict[str, str]]:
    """Return the status, stage, and reason of each state write, in order."""
    return [
        {key: call[call.index(f"--{key}") + 1] for key in ("status", "stage", "reason")}
        for call in calls
        if "storage.scripts.nightly_upload.nightly_upload_state" in call
    ]


def _releases(calls: list[list[str]]) -> list[list[str]]:
    """Return the release calls of the lock module."""
    return [call for call in calls if "release" in call]


@pytest.mark.parametrize(
    "upload_exit,full_audit,audit_exit", [(0, "0", 0), (9, "0", 0), (0, "1", 0), (0, "1", 7)]
)
def test_nightly_claim_is_released_after_each_ordinary_end(
    tmp_path: Path, upload_exit: int, full_audit: str, audit_exit: int
) -> None:
    """Release the claim after a success, and after the last failed attempt left no writer."""
    result, calls = _run_nightly_wrapper(
        tmp_path,
        f'echo "$UPLOAD_MODE" >> "{tmp_path}/modes.txt"\n'
        f'if [[ "$UPLOAD_MODE" == audit ]]; then exit {audit_exit}; fi\n'
        f"exit {upload_exit}\n",
        NIGHTLY_UPLOAD_FULL_AUDIT=full_audit,
    )
    assert result.returncode == upload_exit, result.stderr
    modes = (tmp_path / "modes.txt").read_text().splitlines()
    # Legacy FULL_AUDIT overrides cannot rejoin the two jobs; a failure runs three attempts.
    assert modes == ["copy"] * (1 if upload_exit == 0 else 3)
    acquire = next(call for call in calls if "acquire" in call)
    assert "--hold-until-release" in acquire
    reclaim = next(call for call in calls if "reclaim" in call)
    assert reclaim[reclaim.index("--owner-host") + 1]
    assert calls.index(reclaim) < calls.index(acquire)
    assert len(_releases(calls)) == 1
    states = _states(calls)
    if upload_exit:
        assert [state["stage"] for state in states].count("upload-retry-wait") == 2
        assert states[-1]["status"] == "failing"
        assert states[-1]["reason"] == "nightly upload exited 9 during upload"
    else:
        assert states[-1]["status"] == "ok"
    assert not (
        tmp_path / "Library/Application Support/IHV/nightly-upload-writer-group"
    ).exists()


def test_nightly_upload_retries_a_failed_attempt(tmp_path: Path) -> None:
    """A failed attempt runs again; only a final failure would report failing."""
    counter = tmp_path / "attempts.txt"
    result, calls = _run_nightly_wrapper(
        tmp_path,
        f'echo x >> "{counter}"\n[[ $(wc -l < "{counter}") -ge 2 ]] || exit 1\n',
    )
    assert result.returncode == 0, result.stderr
    assert len(counter.read_text().splitlines()) == 2
    states = _states(calls)
    assert [state["status"] for state in states].count("failing") == 0
    wait = next(state for state in states if state["stage"] == "upload-retry-wait")
    assert wait["status"] == "running"
    assert wait["reason"] == "upload attempt 1 of 3 exited 1; next attempt in 0 s"
    assert states[-1]["status"] == "ok"
    assert len(_releases(calls)) == 1


def test_nightly_claim_stays_after_a_signal(tmp_path: Path) -> None:
    """A stop request reaches the upload, and the run keeps its claim."""
    result, calls = _run_nightly_wrapper(
        tmp_path,
        f'echo x >> "{tmp_path}/attempts.txt"\nkill -TERM "$PPID"\nsleep 20\n',
    )
    assert result.returncode == 143, result.stderr
    assert len((tmp_path / "attempts.txt").read_text().splitlines()) == 1
    assert _releases(calls) == []
    assert (
        "Retained inventory lock fixture-token: a TERM signal stopped the run" in result.stderr
    )
    assert _states(calls)[-1]["reason"] == (
        "nightly upload exited 143 during upload; kept inventory lock fixture-token because a "
        "TERM signal stopped the run"
    )


def test_nightly_claim_stays_while_a_writer_outlives_the_upload(tmp_path: Path) -> None:
    """A writer left in the upload process group keeps the claim and stops the retries."""
    import signal

    group_file = tmp_path / "Library/Application Support/IHV/nightly-upload-writer-group"
    result, calls = _run_nightly_wrapper(
        tmp_path,
        f'echo x >> "{tmp_path}/attempts.txt"\n'
        "sleep 30 </dev/null >/dev/null 2>&1 &\nexit 9\n",
    )
    group = int(group_file.read_text())
    try:
        assert result.returncode == 9, result.stderr
        assert len((tmp_path / "attempts.txt").read_text().splitlines()) == 1
        assert _releases(calls) == []
        reason = _states(calls)[-1]["reason"]
        assert reason.startswith("nightly upload exited 9 during upload; kept inventory lock")
        assert reason.endswith(f"because process group {group} of the upload still runs")
    finally:
        os.killpg(group, signal.SIGTERM)


def test_nightly_reclaim_waits_for_an_earlier_writer_group(tmp_path: Path) -> None:
    """No abandoned claim is reclaimed while the recorded writer group of a run still runs."""
    writer = subprocess.Popen(["sleep", "30"], start_new_session=True)
    group_file = tmp_path / "Library/Application Support/IHV/nightly-upload-writer-group"
    group_file.parent.mkdir(parents=True)
    group_file.write_text(f"{writer.pid}\n")
    try:
        result, calls = _run_nightly_wrapper(tmp_path, "exit 0\n")
    finally:
        writer.kill()
        writer.wait()
    assert result.returncode == 0, result.stderr
    assert not [call for call in calls if "reclaim" in call]
    assert f"Upload process group {writer.pid} of an earlier run still runs" in result.stderr
    assert len(_releases(calls)) == 1
