"""Protect local ODM upload verification, diagnostics and cleanup ordering."""

import os
import hashlib
import shlex
import shutil
import subprocess

import pytest

from ingestion.odm.direct.local_job import (
    _local_upload_script,
    _upload_result_script,
    _upload_script,
    build_local_odm_diagnostic_job,
    build_local_odm_job,
)
from tests.support.direct_odm_job_test_support import local_rgb_entry
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize(
    "processor_exit,check_exit,check_stage,expected",
    [(0, 0, "all", 0), (7, 0, "all", 7), (0, 9, "all", 9), (0, 9, "bulk", 9)],
)
def test_upload_verifies_before_cleanup(
    tmp_path, processor_exit, check_exit, check_stage, expected
):
    """A failed processor or verification retains local files and fails the Job."""
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    write_executable(
        executable,
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
        'case " $* " in *" --files-from-raw "*) '
        'if [ "$CHECK_STAGE" = bulk ]; then exit 0; fi ;; esac\n'
        'if [ "$1" = check ]; then exit "$CHECK_EXIT"; fi\n',
    )
    calls = tmp_path / "calls"
    script = _upload_script(str(work), "IHV/PUBLISHED/example", "example").replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
            "CHECK_EXIT": str(check_exit),
            "CHECK_STAGE": check_stage,
        },
        check=False,
    )
    assert result.returncode == expected
    assert work.exists() == (expected != 0)
    lines = calls.read_text().splitlines()
    assert lines[0].startswith("copy ") and lines[1].startswith("check ")
    assert "s3:ihv-cenic/IHV/PUBLISHED/example/derivatives/" in lines[0]
    assert "IHV/SORTED/" not in lines[0]
    assert "--download" in lines[1]
    assert all("--exclude /images/**" in line or "--files-from-raw" in line for line in lines)
    if processor_exit == 0 and check_exit == 0:
        assert len(lines) == 4
        assert "--files-from-raw" in lines[0]
        assert "--exclude /images/**" in lines[2]
    assert ("odm-checkpoints" in lines[0]) == (processor_exit != 0)


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_diagnostic_upload_stays_outside_public_derivatives(tmp_path, processor_exit):
    """A diagnostic result uses its own private prefix and keeps the failure status."""
    job = build_local_odm_diagnostic_job(
        {**local_rgb_entry(), "workspace_mode": "node_local"},
        job_name="map-odm-diagnostic-rgb-example",
        metadata_job_name="map-odm-metadata-rgb-example",
    )
    pod = pod_spec_of(job)
    process = pod["initContainers"][1]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert "map-odm-metadata-rgb-example" in process["args"][0]
    assert job["metadata"]["labels"]["ihv.cenic/diagnostic"] == "true"

    work = tmp_path / "odm-rgb-example"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    write_executable(executable, '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n')
    calls = tmp_path / "calls"
    script = (
        pod["containers"][0]["args"][0]
        .replace("/workspace/odm-rgb-example", str(work))
        .replace("/config/rclone", str(tmp_path / "config"))
        .replace("/odm-diagnostics", str(tmp_path / "diagnostics"))
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
        },
        check=False,
    )

    assert result.returncode == processor_exit
    assert work.exists() == (processor_exit != 0)
    lines = calls.read_text().splitlines()
    assert len(lines) == (2 if processor_exit else 4)
    assert all("s3:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/" in line for line in lines)
    assert all("IHV/PUBLISHED/" not in line for line in lines)
    destination = "checkpoint/" if processor_exit else "output/"
    assert all(destination in line for line in lines)


def test_checkpoint_filter_keeps_nested_undistorted_images(tmp_path):
    """Exclude source images while retaining photos needed to resume texturing."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is not installed")
    root = tmp_path / "project"
    source = root / "images" / "source.TIF"
    cached = root / "opensfm" / "undistorted" / "images" / "source.TIF.tif"
    source.parent.mkdir(parents=True)
    cached.parent.mkdir(parents=True)
    source.write_bytes(b"raw")
    cached.write_bytes(b"undistorted")
    result = subprocess.run(
        [rclone, "lsf", "-R", "--files-only", str(root), "--exclude", "/images/**"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == ["opensfm/undistorted/images/source.TIF.tif"]


def test_bulk_upload_failure_retains_verified_orthomosaic_and_reviews(tmp_path):
    """A late transfer failure must leave the completed deliverables recoverable."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is not installed")
    work = tmp_path / "work with spaces"
    output = tmp_path / "remote-output"
    artifacts = {
        "odm_orthophoto/odm_orthophoto.tif": b"completed orthomosaic",
        "odm_report/stats.json": b'{"reconstructed_shots":456}',
        "odm_geometry_guard.json": b'{"status":"pass"}',
        "odm-selected-source-review.json": b'{"status":"pass"}',
    }
    for name, data in {**artifacts, "images/source.TIF": b"raw"}.items():
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (work / "local-process.exit").write_text("0\n")
    wrapper = tmp_path / "rclone"
    write_executable(
        wrapper,
        '#!/bin/sh\ncase " $* " in\n'
        '  *" --files-from-raw "*) ;;\n'
        '  *) if [ "$1" = copy ]; then exit 19; fi ;;\nesac\n'
        f'exec {shlex.quote(rclone)} "$@"\n',
    )
    script = _upload_result_script(str(work), str(output), str(tmp_path / "checkpoint"))
    result = subprocess.run(
        ["/bin/sh", "-c", script.replace("/config/rclone", str(tmp_path / "config"))],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 19, result.stderr
    assert work.is_dir()
    for name, data in artifacts.items():
        assert (output / name).read_bytes() == data
    receipt = (output / "odm-priority-artifacts.sha256").read_text()
    for name, data in artifacts.items():
        assert f"{hashlib.sha256(data).hexdigest()}  {name}\n" in receipt
    assert not (output / "images").exists()


@pytest.mark.parametrize(
    "processor_exit,stage,failures,check_exit,expected,attempts",
    [
        (0, "priority", 1, 5, 0, 2),
        (0, "bulk", 1, 5, 0, 2),
        (7, "bulk", 1, 5, 7, 2),
        (0, "priority", 5, 5, 5, 3),
        (0, "bulk", 5, 5, 5, 3),
        (0, "bulk", 5, 1, 1, 1),
        (0, "bulk", 5, 7, 7, 1),
        (0, "bulk", 5, 10, 10, 1),
        (0, "bulk", 5, 137, 137, 1),
    ],
)
def test_upload_retries_only_temporary_verification_failures(
    tmp_path, processor_exit, stage, failures, check_exit, expected, attempts
):
    """Temporary verification can recover without repeating copy or hiding failures."""
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    calls = tmp_path / "calls"
    sleeps = tmp_path / "sleeps"
    binary = tmp_path / "rclone"
    write_executable(
        binary,
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
        'stage=bulk\ncase " $* " in *" --files-from-raw "*) stage=priority;; esac\n'
        'if [ "$1" = check ] && [ "$stage" = "$FAIL_STAGE" ]; then\n'
        '  count=0; test ! -f "$COUNTER" || count=$(cat "$COUNTER")\n'
        '  count=$((count + 1)); printf "%s" "$count" > "$COUNTER"\n'
        '  if [ "$count" -le "$FAILURES" ]; then\n'
        '    printf "injected verification failure\\n" >&2; exit "$CHECK_EXIT"\n'
        "  fi\nfi\nexit 0\n",
    )
    sleep = tmp_path / "sleep"
    write_executable(sleep, '#!/bin/sh\nprintf "%s\\n" "$*" >> "$SLEEPS"\n')
    diagnostics = tmp_path / "diagnostics"
    command = _upload_result_script(str(work), "output", "checkpoint")
    script = _local_upload_script(command, str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
            "SLEEPS": str(sleeps),
            "COUNTER": str(tmp_path / "count"),
            "FAIL_STAGE": stage,
            "FAILURES": str(failures),
            "CHECK_EXIT": str(check_exit),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert work.exists() == (expected != 0)
    commands = calls.read_text().splitlines()
    failed_checks = [
        c
        for c in commands
        if c.startswith("check ") and ("--files-from-raw" in c) == (stage == "priority")
    ]
    assert len(failed_checks) == attempts
    copy_commands = [c for c in commands if c.startswith("copy ")]
    assert len(copy_commands) == (
        1 if processor_exit or stage == "priority" and expected else 2
    )
    for c in copy_commands:
        assert "--retries 3" in c and "--low-level-retries 5" in c
        assert "--retries-sleep 15s" in c
        assert "--ignore-existing" not in c and "--ignore-times" not in c
    assert all("--download" in c and "--one-way" in c for c in failed_checks)
    assert (sleeps.read_text().splitlines() if sleeps.exists() else []) == [
        str(15 * n) for n in range(1, attempts)
    ]
    log = (diagnostics / "local-upload.log").read_text()
    assert f"upload stage={stage} attempt=1 exit={check_exit}" in log
    assert (diagnostics / "local-upload.exit").read_text() == f"{expected}\n"
    assert (diagnostics / "local-upload-capture.exit").read_text() == "0\n"


@pytest.mark.parametrize("processor_exit,transfer_exit", [(0, 0), (0, 9), (7, 0)])
def test_upload_diagnostics_survive_local_workspace_cleanup(
    tmp_path, processor_exit, transfer_exit
):
    """Retain both uploader output channels and its actual exit on the shared claim."""
    job = build_local_odm_job(local_rgb_entry(), batch_id="capture", job_name="capture-upload")
    upload = pod_spec_of(job)["containers"][0]
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    write_executable(
        executable,
        '#!/bin/sh\nprintf "transfer stdout\\n"\nprintf "transfer stderr\\n" >&2\n'
        'exit "$TRANSFER_EXIT"\n',
    )
    evidence = tmp_path / "evidence"
    script = (
        upload["args"][0]
        .replace("/workspace/odm-rgb-example", str(work))
        .replace("/config/rclone", str(tmp_path / "config"))
        .replace("/odm-diagnostics", str(evidence))
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "TRANSFER_EXIT": str(transfer_exit),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    expected = transfer_exit or processor_exit
    assert result.returncode == expected, result.stderr
    assert work.exists() == (expected != 0)
    diagnostics = evidence / "local-process-logs/capture-upload"
    assert "transfer stdout\n" in (diagnostics / "local-upload.log").read_text()
    assert "transfer stderr\n" in (diagnostics / "local-upload.log").read_text()
    assert (diagnostics / "local-upload.exit").read_text() == f"{expected}\n"
    assert "transfer stdout" in result.stdout and "transfer stderr" in result.stdout
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in upload["volumeMounts"]


@pytest.mark.parametrize("upload_exit", [0, 13])
def test_upload_log_failure_cannot_hide_actual_upload_status(tmp_path, upload_exit):
    """A failed logger must fail capture while preserving the uploader's own status."""
    diagnostics = tmp_path / "diagnostics"
    (diagnostics / "local-upload.log").mkdir(parents=True)
    command = f"printf 'upload progress\\n'; exit {upload_exit}"
    script = _local_upload_script(command, str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == (upload_exit or 1)
    assert (diagnostics / "local-upload.exit").read_text() == f"{upload_exit}\n"
    assert (diagnostics / "local-upload-capture.exit").read_text() == "1\n"


def test_upload_diagnostics_setup_failure_prevents_unlogged_transfer(tmp_path):
    """Do not start the transfer when its durable log directory cannot be created."""
    diagnostics = tmp_path / "not-a-directory"
    diagnostics.write_text("occupied")
    marker = tmp_path / "transfer-started"
    script = _local_upload_script(f"touch {shlex.quote(str(marker))}", str(diagnostics))
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode != 0
    assert not marker.exists()


@pytest.mark.parametrize("upload_exit", [0, 13])
@pytest.mark.parametrize("blocked", ["local-upload.exit", "local-upload-capture.exit"])
def test_upload_receipt_failure_preserves_upload_error(tmp_path, upload_exit, blocked):
    """Failed receipt writes cannot replace a transfer error or permit false success.

    A failed redirection exits 1 in Bash and 2 in Dash, so a successful upload with a failed
    receipt only needs a nonzero exit.
    """
    diagnostics = tmp_path / "diagnostics"
    (diagnostics / blocked).mkdir(parents=True)
    script = _local_upload_script(f"exit {upload_exit}", str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    if upload_exit:
        assert result.returncode == upload_exit
    else:
        assert result.returncode != 0


@pytest.mark.parametrize("upload_exit", [0, 13])
def test_upload_fifo_cleanup_does_not_replace_captured_status(tmp_path, upload_exit):
    """Disposable FIFO cleanup cannot change the recorded upload outcome."""
    executable = tmp_path / "rm"
    write_executable(executable, "#!/bin/sh\nexit 8\n")
    script = _local_upload_script(f"exit {upload_exit}", str(tmp_path / "diagnostics"))
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == upload_exit
